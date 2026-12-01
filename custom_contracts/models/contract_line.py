from odoo import api, fields, models


class SolfixContractLine(models.Model):
    _name = "solfix.contract.line"
    _description = "Cuota de contrato"
    _order = "contract_id, sequence, id"

    contract_id = fields.Many2one(
        "solfix.contract", string="Contrato", required=True, ondelete="cascade", index=True
    )
    sequence = fields.Integer(default=10)
    company_id = fields.Many2one(related="contract_id.company_id", store=True)
    currency_id = fields.Many2one(related="contract_id.currency_id", store=True)
    product_id = fields.Many2one(
        "product.product",
        string="Producto",
        required=True,
        domain=[("sale_ok", "=", True)],
    )
    name = fields.Text(
        string="Descripción", compute="_compute_from_product", store=True, readonly=False, required=True,
        precompute=True,
    )
    quantity = fields.Float(string="Cantidad", default=1.0, digits="Product Unit")
    price_unit = fields.Monetary(
        string="Precio mensual",
        compute="_compute_from_product",
        store=True,
        readonly=False,
        precompute=True,
        help="Importe de un mes. En cada factura se multiplica por los meses del periodo.",
    )
    discount = fields.Float(string="Desc. %", digits="Discount")
    tax_ids = fields.Many2many(
        "account.tax",
        string="Impuestos",
        compute="_compute_from_product",
        store=True,
        readonly=False,
        precompute=True,
        domain="[('type_tax_use', '=', 'sale'), ('company_id', 'parent_of', company_id)]",
    )
    price_subtotal = fields.Monetary(
        string="Subtotal mensual", compute="_compute_price_subtotal", store=True, precompute=True
    )

    @api.depends("product_id")
    def _compute_from_product(self):
        for line in self:
            product = line.product_id
            if not product:
                continue
            line.name = product.get_product_multiline_description_sale() or product.display_name
            price = product.lst_price
            if line.currency_id and product.currency_id and line.currency_id != product.currency_id:
                price = product.currency_id._convert(
                    price, line.currency_id, line.company_id or self.env.company,
                    fields.Date.context_today(line),
                )
            line.price_unit = price
            taxes = product.taxes_id._filter_taxes_by_company(line.company_id or self.env.company)
            fpos = line.contract_id.fiscal_position_id
            line.tax_ids = fpos.map_tax(taxes) if fpos else taxes

    @api.depends("quantity", "price_unit", "discount")
    def _compute_price_subtotal(self):
        for line in self:
            line.price_subtotal = line.quantity * line.price_unit * (1 - (line.discount or 0.0) / 100.0)
