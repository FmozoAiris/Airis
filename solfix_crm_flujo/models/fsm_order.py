from odoo import fields, models


class FsmOrder(models.Model):
    _inherit = "fsm.order"

    def write(self, vals):
        res = super().write(vals)
        if "stage_id" in vals:
            self.filtered(lambda o: o.stage_id.is_closed)._solfix_mark_lead_installed()
        return res

    def _solfix_mark_lead_installed(self):
        """Al completar la instalación, la oportunidad pasa a estado comercial Instalado."""
        for order in self:
            sale = order.sale_id or order.sale_line_id.order_id
            lead = sale.opportunity_id
            if not lead:
                continue
            date = order.date_end.date() if order.date_end else fields.Date.context_today(order)
            vals = {"x_fecha_instalado": date}
            if lead.x_estado_comercial in (False, "pendiente_instalacion"):
                vals["x_estado_comercial"] = "instalado"
            lead.sudo().write(vals)
            lead.sudo().message_post(
                body=self.env._(
                    "Instalación completada (%(order)s) el %(date)s.",
                    order=order.name,
                    date=date.strftime("%d/%m/%Y"),
                )
            )
