CREATE DATABASE IF NOT EXISTS sentinel_erp;

USE sentinel_erp;

CREATE TABLE IF NOT EXISTS res_partner (
    id INT AUTO_INCREMENT PRIMARY KEY,
    tenant_id VARCHAR(50) NOT NULL,
    name VARCHAR(120) NOT NULL,
    email VARCHAR(120) NOT NULL,
    tax_id VARCHAR(50) NOT NULL,
    tier ENUM('standard', 'enterprise') DEFAULT 'standard',
    credit_limit DECIMAL(10, 2) DEFAULT 1000.00,
    INDEX idx_partner_tenant (tenant_id)
);

CREATE TABLE IF NOT EXISTS sale_order (
    id INT AUTO_INCREMENT PRIMARY KEY,
    tenant_id VARCHAR(50) NOT NULL,
    order_ref VARCHAR(30) NOT NULL,
    partner_id INT NOT NULL,
    amount_total DECIMAL(10, 2) NOT NULL,
    status ENUM(
        'draft',
        'confirmed',
        'disputed',
        'refunded'
    ) DEFAULT 'confirmed',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uq_tenant_order (tenant_id, order_ref),
    FOREIGN KEY (partner_id) REFERENCES res_partner (id)
);

CREATE TABLE IF NOT EXISTS stock_quant (
    id INT AUTO_INCREMENT PRIMARY KEY,
    tenant_id VARCHAR(50) NOT NULL,
    sku VARCHAR(50) NOT NULL,
    product_name VARCHAR(120) NOT NULL,
    qty_available INT NOT NULL DEFAULT 0,
    unit_price DECIMAL(10, 2) NOT NULL,
    UNIQUE KEY uq_tenant_sku (tenant_id, sku)
);

CREATE TABLE IF NOT EXISTS agent_audit_log (
    id INT AUTO_INCREMENT PRIMARY KEY,
    tenant_id VARCHAR(50) NOT NULL,
    user_id VARCHAR(50) NOT NULL,
    trace_id VARCHAR(64) NOT NULL,
    tool_name VARCHAR(80) NOT NULL,
    access_level ENUM(
        'READ',
        'WRITE_PROPOSED',
        'BLOCKED'
    ) NOT NULL,
    payload_summary TEXT NOT NULL,
    executed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_audit_tenant (tenant_id, user_id)
);

INSERT INTO
    res_partner (
        tenant_id,
        name,
        email,
        tax_id,
        tier,
        credit_limit
    )
VALUES (
        'tenant_alpha',
        'Acme Logistics Pvt Ltd',
        'billing@acmelogistics.in',
        'GSTIN22AAAAA0000A1Z5',
        'enterprise',
        5000.00
    ),
    (
        'tenant_beta',
        'Bistro Fresh Foods',
        'orders@bistrofresh.com',
        'GSTIN27BBBBB1111B2Z6',
        'standard',
        800.00
    );

INSERT INTO
    sale_order (
        tenant_id,
        order_ref,
        partner_id,
        amount_total,
        status
    )
VALUES (
        'tenant_alpha',
        'SO-2026-101',
        1,
        1250.00,
        'disputed'
    ),
    (
        'tenant_beta',
        'SO-2026-102',
        2,
        240.00,
        'disputed'
    );

INSERT INTO
    stock_quant (
        tenant_id,
        sku,
        product_name,
        qty_available,
        unit_price
    )
VALUES (
        'tenant_alpha',
        'SKU-IND-01',
        'Industrial Thermal Sensor',
        42,
        125.00
    ),
    (
        'tenant_beta',
        'SKU-PKG-09',
        'Cold-Chain Insulated Crate',
        5,
        60.00
    );