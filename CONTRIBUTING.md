# Contributing

Thank you for helping. For anything larger than a fix, open an issue first so we can agree on the approach.

1. Set up the project with [docs/development.md](docs/development.md).
2. Make the change with its tests. A bug fix starts with a test that fails.
3. Run the linters, type checks and tests listed in the [README](README.md#develop).
4. Write commits as `type(scope): summary`, for example `fix(shifts): count night turns once`.
5. Open a pull request that says what changes for the user and how you checked it.

Some rules protect the people behind the data:

- Never commit real incidents, people, addresses, patrol routes or credentials. Fixtures are invented.
- Check permissions on the server and cover them with a test.
- A new table with municipal data needs `organization_id` and a row-level security policy.
- Decisions about who is sent where stay with a person.
- Interface text is in Spanish. Code, commits and documentation are in English.

By taking part you accept the [code of conduct](CODE_OF_CONDUCT.md).
