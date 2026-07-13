DROP TABLE IF EXISTS phone_info;
DROP TABLE IF EXISTS laptop_info;
DROP TABLE IF EXISTS earphone_info;
DROP TABLE IF EXISTS sales_report;
DROP TABLE IF EXISTS inventory;
DROP TABLE IF EXISTS reviews;
DROP TABLE IF EXISTS promotions;
DROP TABLE IF EXISTS product_tags;
DROP TABLE IF EXISTS product_sources;
DROP TABLE IF EXISTS product_specs;

CREATE TABLE phone_info (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    model_name TEXT NOT NULL,
    brand TEXT NOT NULL,
    price INTEGER NOT NULL,
    battery_capacity INTEGER NOT NULL,
    storage TEXT NOT NULL,
    chip TEXT NOT NULL DEFAULT '',
    stock INTEGER NOT NULL,
    sales INTEGER NOT NULL
);

CREATE TABLE laptop_info (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    model_name TEXT NOT NULL,
    brand TEXT NOT NULL,
    price INTEGER NOT NULL,
    cpu TEXT NOT NULL,
    memory TEXT NOT NULL,
    stock INTEGER NOT NULL,
    sales INTEGER NOT NULL
);

CREATE TABLE earphone_info (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    model_name TEXT NOT NULL,
    brand TEXT NOT NULL,
    price INTEGER NOT NULL,
    battery_life REAL NOT NULL,
    noise_cancelling TEXT NOT NULL,
    stock INTEGER NOT NULL,
    sales INTEGER NOT NULL
);

CREATE TABLE sales_report (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_table TEXT NOT NULL,
    model_name TEXT NOT NULL,
    month TEXT NOT NULL,
    sales_volume INTEGER NOT NULL,
    sales_amount INTEGER NOT NULL
);

CREATE TABLE inventory (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_table TEXT NOT NULL,
    model_name TEXT NOT NULL,
    warehouse TEXT NOT NULL,
    stock INTEGER NOT NULL,
    restock_status TEXT NOT NULL
);

CREATE TABLE reviews (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_table TEXT NOT NULL,
    model_name TEXT NOT NULL,
    rating REAL NOT NULL,
    review_count INTEGER NOT NULL,
    positive_rate REAL NOT NULL,
    data_note TEXT NOT NULL
);

CREATE TABLE promotions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_table TEXT NOT NULL,
    model_name TEXT NOT NULL,
    promo_price INTEGER NOT NULL,
    discount_label TEXT NOT NULL,
    start_date TEXT NOT NULL,
    end_date TEXT NOT NULL,
    data_note TEXT NOT NULL
);

CREATE TABLE product_tags (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_table TEXT NOT NULL,
    model_name TEXT NOT NULL,
    tag TEXT NOT NULL,
    tag_source TEXT NOT NULL
);

CREATE TABLE product_sources (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_table TEXT NOT NULL,
    model_name TEXT NOT NULL,
    source_name TEXT NOT NULL,
    source_url TEXT NOT NULL,
    source_type TEXT NOT NULL,
    collected_at TEXT NOT NULL
);

CREATE TABLE product_specs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_table TEXT NOT NULL,
    model_name TEXT NOT NULL,
    release_date TEXT NOT NULL,
    color_options TEXT NOT NULL,
    weight TEXT NOT NULL,
    screen_size TEXT NOT NULL,
    warranty TEXT NOT NULL,
    connectivity TEXT NOT NULL,
    spec_note TEXT NOT NULL,
    image_url TEXT NOT NULL DEFAULT ''
);

CREATE INDEX idx_phone_price ON phone_info(price);
CREATE INDEX idx_phone_battery ON phone_info(battery_capacity);
CREATE INDEX idx_phone_sales ON phone_info(sales);
CREATE INDEX idx_laptop_price ON laptop_info(price);
CREATE INDEX idx_laptop_sales ON laptop_info(sales);
CREATE INDEX idx_earphone_price ON earphone_info(price);
CREATE INDEX idx_earphone_noise ON earphone_info(noise_cancelling);
CREATE INDEX idx_earphone_sales ON earphone_info(sales);
CREATE INDEX idx_sales_product_month ON sales_report(product_table, model_name, month);
CREATE INDEX idx_sales_month_volume ON sales_report(month, sales_volume);
CREATE INDEX idx_inventory_product ON inventory(product_table, model_name);
CREATE INDEX idx_inventory_stock ON inventory(stock);
CREATE INDEX idx_inventory_restock ON inventory(restock_status);
CREATE INDEX idx_reviews_product ON reviews(product_table, model_name);
CREATE INDEX idx_reviews_rating ON reviews(rating);
CREATE INDEX idx_promotions_product ON promotions(product_table, model_name);
CREATE INDEX idx_promotions_date ON promotions(start_date, end_date);
CREATE INDEX idx_product_tags_product ON product_tags(product_table, model_name);
CREATE INDEX idx_product_tags_tag ON product_tags(tag);
CREATE INDEX idx_product_sources_product ON product_sources(product_table, model_name);
CREATE INDEX idx_product_specs_product ON product_specs(product_table, model_name);
