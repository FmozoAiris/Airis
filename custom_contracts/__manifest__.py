{
    "name": "Solfix - Contratos y cuotas",
    "summary": "Contratos de arrendamiento, mantenimiento y renting con cuotas "
    "periódicas, facturación automática y avisos de fin de contrato",
    "version": "20.0.1.0.0",
    "category": "Sales",
    "author": "Solfix FM",
    "license": "LGPL-3",
    "depends": ["sale_crm", "account"],
    "data": [
        "security/ir.access.csv",
        "data/contract_data.xml",
        "wizard/contract_cancel_views.xml",
        "views/contract_views.xml",
        "views/product_views.xml",
        "views/sale_order_views.xml",
        "views/crm_lead_views.xml",
        "views/account_move_views.xml",
        "views/menus.xml",
    ],
    "installable": True,
    "application": False,
}
