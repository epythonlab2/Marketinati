# Research-run reproducibility metadata

Each newly created research run stores a versioned, non-secret snapshot in
`reproducibility_snapshot`. The API returns the same snapshot as part of the
research-run response.

## Captured fields

- Snapshot schema version and capture timestamp.
- Workflow version.
- Research query and target geography.
- AI provider, model, optional model version, and validated non-secret
  generation settings.
- Application, prompt, and source-catalogue versions when those identifiers
  are available. Missing values remain `null`; they are not guessed.

The snapshot is captured once when a run is first created. An idempotent
request that returns an existing active run does not replace it. Retrying a
failed run also preserves the original snapshot, so the record describes the
configuration under which the original run was created.

## Secret handling

The snapshot must never contain API keys, access or refresh tokens, passwords,
authorization headers, credentials, or private keys. Nested settings are
validated for secret-like keys, credential-like bearer values, and JSON
compatibility. Provider credentials remain in backend-only environment
configuration and are not copied into run metadata.

## Historical runs and limitations

Rows created before this migration receive schema version `0` and status
`legacy_unknown`. Their missing historical configuration is not reconstructed
or inferred.

This snapshot is an audit record of known inputs and version identifiers. It
does not guarantee bit-for-bit replay: external source content can change or
disappear, and local model artifacts or runtime environments may not be
preserved. Unknown versions remain explicitly unknown.
