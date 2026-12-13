-- La columna se calcula automáticamente a partir de la fecha de los eventos.
-- Aplicar primero en una transacción; conservar todos los registros existentes.
BEGIN;
ALTER TABLE recomendaciones
    ADD COLUMN IF NOT EXISTS fecha_vigencia DATE GENERATED ALWAYS AS (fecha + 1) STORED;
CREATE INDEX IF NOT EXISTS idx_recomendaciones_vigencia
    ON recomendaciones (fecha_vigencia, advertiser_id, modelo);
COMMIT;
