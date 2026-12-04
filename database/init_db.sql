-- SeatFlow PostgreSQL initialization script
-- Run as a PostgreSQL superuser (e.g., postgres):
--   psql -U postgres -f database/init_db.sql

SELECT 'CREATE DATABASE seatflow_db'
WHERE NOT EXISTS (
    SELECT FROM pg_database WHERE datname = 'seatflow_db'
)\gexec
