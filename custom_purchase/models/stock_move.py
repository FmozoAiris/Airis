from odoo import models


def _purchase_lines_to_replenish(moves, before):
    lowered = moves.filtered(
        lambda m: m.id in before
        and m.uom_id.compare(m.quantity, before[m.id]) < 0
    )
    return lowered.purchase_line_id.filtered(lambda l: l.order_id.state == "purchase")


def _incoming_done_purchase_moves(moves):
    return moves.filtered(
        lambda m: m.state == "done" and m.purchase_line_id and m.picking_code == "incoming"
    )


class StockMove(models.Model):
    _inherit = "stock.move"

    def write(self, vals):
        if "quantity" not in vals:
            return super().write(vals)
        moves = _incoming_done_purchase_moves(self)
        before = {m.id: m.quantity for m in moves}
        res = super().write(vals)
        lines = _purchase_lines_to_replenish(moves, before)
        if lines:
            lines._create_or_update_picking()
        return res


class StockMoveLine(models.Model):
    _inherit = "stock.move.line"

    def write(self, vals):
        if "quantity" not in vals:
            return super().write(vals)
        moves = _incoming_done_purchase_moves(self.move_id)
        before = {m.id: m.quantity for m in moves}
        res = super().write(vals)
        lines = _purchase_lines_to_replenish(moves, before)
        if lines:
            lines._create_or_update_picking()
        return res
