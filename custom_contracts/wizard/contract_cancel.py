from odoo import fields, models


class SolfixContractCancel(models.TransientModel):
    _name = "solfix.contract.cancel"
    _description = "Baja de contrato"

    contract_id = fields.Many2one("solfix.contract", required=True)
    date_cancel = fields.Date(
        string="Fecha de baja",
        required=True,
        default=fields.Date.context_today,
        help="Último día de servicio. No se facturan periodos posteriores. "
        "Si es una fecha futura, el contrato sigue en vigor hasta ese día.",
    )
    reason = fields.Text(string="Motivo")

    def action_confirm(self):
        self.ensure_one()
        self.contract_id._do_cancel(self.date_cancel, self.reason)
        return {"type": "ir.actions.act_window_close"}
