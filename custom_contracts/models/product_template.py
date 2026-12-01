from odoo import fields, models


class ProductTemplate(models.Model):
    _inherit = "product.template"

    solfix_contract_recurring = fields.Boolean(
        string="Cuota de contrato",
        help="Producto que se cobra como cuota mensual (arrendamiento, mantenimiento, renting). "
        "Al confirmar una venta con este producto se crea un contrato y la línea no se factura "
        "desde la venta, sino periodo a periodo desde el contrato. "
        "El precio de venta es el importe de un mes.",
    )
