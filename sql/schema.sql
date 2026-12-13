CREATE TABLE IF NOT EXISTS recomendaciones (
    fecha DATE NOT NULL,
    fecha_vigencia DATE GENERATED ALWAYS AS (fecha + 1) STORED,
    advertiser_id TEXT NOT NULL,
    modelo TEXT NOT NULL CHECK (modelo IN ('TopProduct', 'TopCTR')),
    posicion INTEGER NOT NULL CHECK (posicion BETWEEN 1 AND 20),
    product_id TEXT NOT NULL,
    puntuacion DOUBLE PRECISION NOT NULL,
    PRIMARY KEY (fecha, advertiser_id, modelo, posicion)
);
CREATE INDEX IF NOT EXISTS idx_recomendaciones_advertiser_fecha
    ON recomendaciones (advertiser_id, fecha DESC);
CREATE INDEX IF NOT EXISTS idx_recomendaciones_vigencia
    ON recomendaciones (fecha_vigencia, advertiser_id, modelo);
