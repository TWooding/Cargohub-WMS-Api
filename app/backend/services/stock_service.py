"""Voorraadservice (SCRUM-146): de enige plek die voorraadaantallen muteert.

Orders, shipments en transfers roepen deze service aan in plaats van zelf
``Inventory``-regels te wijzigen. Zo staan de regels maar op één plek:

- geen enkel aantal komt onder 0 (CHK-10, 409);
- vrije voorraad = ``quantity_on_hand - quantity_allocated``;
- welke locatie bij allocatie gekozen wordt (PO-besluit SCRUM-91).

De service commit nooit zelf: hij werkt in de unit of work van de aanroepende
flow, zodat een order, shipment of transfer en de voorraad samen slagen of
samen worden teruggedraaid.
"""

from collections.abc import Callable

from app.backend.checks import (
    fields_differ,
    number_bounds,
    reference_exists,
    sufficient_stock,
)
from app.backend.flows.unit_of_work import UnitOfWork
from app.backend.models import Inventory, Location

# Ruime bovengrens voor interne lijsten (één item heeft hooguit tientallen regels).
MAX_ROWS = 100_000


def free_stock(row: Inventory) -> int:
    return row.quantity_on_hand - row.quantity_allocated


class StockService:
    def __init__(self, uow: UnitOfWork):
        self.inventories = uow.repo(Inventory)
        self.locations = uow.repo(Location)

    # ---- transfers -----------------------------------------------------------

    def move(
        self, item_id: int, from_location_id: int, to_location_id: int, amount: int
    ) -> tuple[Inventory, Inventory]:
        """Verplaats ``amount`` stuks van de ene naar de andere locatie.

        De bron moet genoeg vrije voorraad hebben; een bron zonder voorraadregel
        geeft ook 409. Bestaat de doelregel nog niet, dan wordt die aangemaakt.
        """
        number_bounds(amount, "amount", gt=0)
        fields_differ(
            from_location_id, to_location_id, ("from_location_id", "to_location_id")
        )
        source = self._row(item_id, from_location_id)
        if source is None:
            sufficient_stock(0, 0, amount)
        sufficient_stock(source.quantity_on_hand, source.quantity_allocated, amount)
        target = self._row(item_id, to_location_id) or self._new_row(
            item_id, to_location_id
        )
        source = self._change(source, "quantity_on_hand", -amount)
        target = self._change(target, "quantity_on_hand", amount)
        return source, target

    # ---- orders ----------------------------------------------------------------

    def allocate(self, item_id: int, warehouse_id: int, delta: int) -> Inventory:
        """Reserveer (``delta > 0``) of geef vrij (``delta < 0``) in ``quantity_allocated``.

        PO-besluit SCRUM-91: reserveren gebeurt op de locatie in het magazijn met
        de meeste vrije voorraad; past het daar niet, dan 409. Vrijgeven gebeurt
        op de locatie met de meeste reservering. Bij gelijke stand wint de
        laagste ``location_id``.
        """
        number_bounds(abs(delta), "|delta|", gt=0)
        rows = self._rows_in_warehouse(item_id, warehouse_id)
        if delta > 0:
            row = self._pick(rows, free_stock, delta)
            sufficient_stock(row.quantity_on_hand, row.quantity_allocated, delta)
        else:
            row = self._pick(rows, lambda r: r.quantity_allocated, -delta)
        return self._change(row, "quantity_allocated", delta)

    # ---- shipments -------------------------------------------------------------

    def order(self, item_id: int, delta: int) -> Inventory:
        """Verhoog of verlaag ``quantity_ordered`` van een item.

        Ophogen gebeurt op de regel met de meeste vrije voorraad, verlagen op de
        regel met het hoogste ``quantity_ordered``. Bij gelijke stand wint de
        laagste ``location_id``.
        """
        number_bounds(abs(delta), "|delta|", gt=0)
        rows = self.inventories.list(0, MAX_ROWS, item_id=item_id)
        if delta > 0:
            row = self._pick(rows, free_stock, delta)
        else:
            row = self._pick(rows, lambda r: r.quantity_ordered, -delta)
        return self._change(row, "quantity_ordered", delta)

    # ---- intern ----------------------------------------------------------------

    def _row(self, item_id: int, location_id: int) -> Inventory | None:
        return self.inventories.find_one(item_id=item_id, location_id=location_id)

    def _new_row(self, item_id: int, location_id: int) -> Inventory:
        reference_exists(self.locations, location_id, "location_id")
        return self.inventories.add(
            Inventory(
                item_id=item_id,
                location_id=location_id,
                quantity_on_hand=0,
                quantity_expected=0,
                quantity_ordered=0,
                quantity_allocated=0,
            )
        )

    def _rows_in_warehouse(self, item_id: int, warehouse_id: int) -> list[Inventory]:
        location_ids = {
            location.id
            for location in self.locations.list(0, MAX_ROWS, warehouse_id=warehouse_id)
        }
        rows = self.inventories.list(0, MAX_ROWS, item_id=item_id)
        return [row for row in rows if row.location_id in location_ids]

    @staticmethod
    def _pick(
        rows: list[Inventory], score: Callable[[Inventory], int], needed: int
    ) -> Inventory:
        """Regel met de hoogste ``score``; geen regels = 0 beschikbaar (CHK-10)."""
        if not rows:
            sufficient_stock(0, 0, needed)
        # min op (-score, location_id): hoogste score, bij gelijke stand laagste locatie.
        return min(rows, key=lambda row: (-score(row), row.location_id))

    def _change(self, row: Inventory, field: str, delta: int) -> Inventory:
        """Tel ``delta`` op bij ``field``; nooit onder 0 (CHK-10)."""
        current = getattr(row, field)
        if delta < 0:
            sufficient_stock(current, 0, -delta)
        return self.inventories.update(row, {field: current + delta})
