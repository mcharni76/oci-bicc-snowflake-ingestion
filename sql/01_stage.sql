-- 01: external stage on OCI Object Storage through the S3-compatible, virtual-hosted endpoint.
-- Prerequisite: Snowflake Support has enabled the endpoint for your account.
-- Before that, this statement fails with: "Endpoint <host> not allowed."
-- Replace the placeholders. The URL must end with a slash. The endpoint has no https:// and no port.
-- Storage integrations are not supported for S3-compatible stages, so credentials are direct.
-- Use a Customer Secret Key whose OCI policy only allows: read buckets, read objects.

CREATE DATABASE IF NOT EXISTS S3COMPAT_POC;
CREATE SCHEMA IF NOT EXISTS S3COMPAT_POC.PUBLIC;

CREATE OR REPLACE STAGE S3COMPAT_POC.PUBLIC.OCI_STAGE
  URL = 's3compat://<bucket>/<prefix>/'
  ENDPOINT = 'vhcompat.objectstorage.<region>.oci.customer-oci.com'
  CREDENTIALS = (AWS_KEY_ID = '<access key id>' AWS_SECRET_KEY = '<secret key>');

LIST @S3COMPAT_POC.PUBLIC.OCI_STAGE;
