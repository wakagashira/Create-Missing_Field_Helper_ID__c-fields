# Missing Fields Helper Seeder

This project generates seed data for the Salesforce object:
`Missing_Fields_Helper__c`

## What it does
- Connects to the currently authenticated SF org via SF CLI
- Finds text fields that are NOT Text(1–255)
- Generates unique, case-insensitive 3-character helper IDs
- Skips already-registered fields
- Outputs JSON ready for `sf data import tree`

## Requirements
- Python 3.9+
- Salesforce CLI (sf)
- Authenticated org

## Usage
```bash
python generate_missing_field_helpers.py
sf data import tree --json --files missing_field_helper_seed.json --sobject Missing_Fields_Helper__c
```

## Notes
- IDs are generated in UPPERCASE
- Helper IDs must be unique and case-insensitive in Salesforce
- Do not delete helper records once created
