-- Database initialization script
-- This script runs automatically when the PostgreSQL container starts for the first time

-- Create extensions if needed
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- Note: the POSTGRES_USER created by the official Postgres image already owns
-- the POSTGRES_DB database, so no explicit GRANT is required here.

-- You can add initial data or schema here if needed
-- For example:
-- INSERT INTO some_table (column1, column2) VALUES ('value1', 'value2');
