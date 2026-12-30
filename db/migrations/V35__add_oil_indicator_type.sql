-- Add the OIL indicator type. A check of an oil indicator stores is_triggered, same as AQUA.
--
-- This migration must contain only the ALTER TYPE: PostgreSQL forbids using a new enum value in the same
-- transaction that added it, and Flyway wraps each migration in one transaction.

-- Mirrored by app.models.indicator.IndicatorType
ALTER TYPE lesiv.indicator_type ADD VALUE IF NOT EXISTS 'OIL';
