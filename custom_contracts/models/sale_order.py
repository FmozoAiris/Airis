from odoo import api, fields, models

from .contract import CONTRACT_TYPES, PERIODICITY


class SaleOrder(models.Model):
    _inherit = "sale.order"

    solfix_contract_months = fields.Integer(string="Duración del contrato (meses)", default=12)
    solfix_contract_periodicity = fields.Selection(
        PERIODICITY, string="Periodicidad de la cuota", default="1"
    )
    solfix_contract_type = fields.Selection(CONTRACT_TYPES, string="Tipología del contrato")
    solfix_has_contract_lines = fields.Boolean(compute="_compute_solfix_has_contract_lines")
    solfix_contract_ids = fields.One2many("solfix.contract", "sale_order_id", string="Contratos")
    solfix_contract_count = fields.Integer(compute="_compute_solfix_contract_count")

    @api.depends("order_line.product_id")
    def _compute_solfix_has_contract_lines(self):
        for order in self:
            order.solfix_has_contract_lines = any(
                order.order_line.mapped("product_id.solfix_contract_recurring")
            )

    def _compute_solfix_contract_count(self):
        for order in self:
            order.solfix_contract_count = len(order.solfix_contract_ids)

    @api.onchange("opportunity_id")
    def _onchange_opportunity_solfix_contract_type(self):
        # Si la oportunidad tiene la tipología configurada en modo desarrollador (x_linea),
        # se propone la misma en el contrato.
        lead = self.opportunity_id
        value = lead and "x_linea" in lead._fields and lead.x_linea
        if value in dict(CONTRACT_TYPES):
            self.solfix_contract_type = value

    def action_confirm(self):
        res = super().action_confirm()
        self._solfix_create_contracts()
        return res

    def _solfix_create_contracts(self):
        contracts = self.env["solfix.contract"]
        for order in self.filtered(lambda o: o.state == "sale" and not o.solfix_contract_ids):
            lines = order.order_line.filtered(
                lambda l: not l.display_type and l.product_id.solfix_contract_recurring
            )
            if not lines:
                continue
            contract = self.env["solfix.contract"].create(order._solfix_prepare_contract_vals(lines))
            contract.message_post_with_source(
                "mail.message_origin_link",
                render_values={"self": contract, "origin": order},
                subtype_xmlid="mail.mt_note",
            )
            contracts |= contract
        return contracts

    def _solfix_prepare_contract_vals(self, lines):
        self.ensure_one()
        vals = {
            "partner_id": self.partner_invoice_id.id or self.partner_id.id,
            "company_id": self.company_id.id,
            "currency_id": self.currency_id.id,
            "user_id": self.user_id.id,
            "sale_order_id": self.id,
            "opportunity_id": self.opportunity_id.id,
            "date_start": fields.Date.context_today(self),
            "duration_months": self.solfix_contract_months or 12,
            "periodicity": self.solfix_contract_periodicity or "1",
            "payment_term_id": self.payment_term_id.id,
            "fiscal_position_id": self.fiscal_position_id.id,
            "line_ids": [
                fields.Command.create(
                    {
                        "product_id": line.product_id.id,
                        "name": line.name,
                        "quantity": line.product_uom_qty,
                        "price_unit": line.price_unit,
                        "discount": line.discount,
                        "tax_ids": [fields.Command.set(line.tax_ids.ids)],
                    }
                )
                for line in lines
            ],
        }
        if self.solfix_contract_type:
            vals["contract_type"] = self.solfix_contract_type
        return vals

    def action_view_solfix_contracts(self):
        self.ensure_one()
        return self.solfix_contract_ids._action_open_list(self.env._("Contratos"))


class SaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    @api.depends("product_id.solfix_contract_recurring")
    def _compute_qty_to_invoice(self):
        # Las cuotas se facturan desde el contrato, periodo a periodo, no desde la venta.
        super()._compute_qty_to_invoice()
        for line in self:
            if line.product_id.solfix_contract_recurring:
                line.qty_to_invoice = 0.0
