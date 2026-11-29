-- Create the test database used exclusively by automated tests.
-- The development database (POSTGRES_DB) is created automatically by the
-- official postgres image. This script runs on first initialization only.
SELECT 'CREATE DATABASE bip_chat_test'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'bip_chat_test')\gexec
