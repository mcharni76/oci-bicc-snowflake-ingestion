# Support case template: enable an S3-compatible endpoint

Fill in the placeholders. Do not paste keys, tokens or full account identifiers beyond what Support needs.

**Subject:** Enable Amazon S3-compatible endpoint for Oracle Cloud Infrastructure Object Storage

**Account:** `<organization>.<account name>` (locator `<locator>`), Snowflake region `<cloud and region>`
**Endpoint:** `vhcompat.objectstorage.<region>.oci.customer-oci.com` (HTTPS, no port)
**Storage vendor:** Oracle Cloud Infrastructure Object Storage, region `<region>`
**Stage URL tested:** `s3compat://<bucket>/<prefix>/`

**What I ran:** `CREATE STAGE` with dummy credentials returned `Endpoint <host> not allowed.` Query ID: `<query id>`.

**Public test suite:** ran with `PAGE_LISTING_TOTAL_SIZE=1005`, suite commit `<commit>`. `<n>` tests, `<n>` failures, `<n>` errors. The log is attached.

Failures, all on negative-path assertions:

- `getBucketLocation`: expected `InvalidAccessKeyId`, got `SignatureDoesNotMatch`
- `putObject`: expected `InvalidAccessKeyId`, got `SignatureDoesNotMatch`
- `getObject`: expected HTTP 403, got HTTP 404

I understand that 404 instead of 403 is an acceptable deviation. Please confirm whether the two `SignatureDoesNotMatch` results need remediation.

**Use case and impact:** `<time-boxed proof of concept>` for scheduled batch loading of Oracle Fusion BICC extracts with `COPY INTO`, replacing an intermediate bucket in another cloud. Timeline: `<your timeline>`.

**Attachment:** the test suite output log (`.log`, `.txt`, `.gz` and `.zip` are accepted file types).
