# Contact details

Asked for 2026-12-29: each official's public contact details (web page, email, phone, office address, contact form), on the site, in the API and in the CSV. A flyer's "contact your officials" section needs these more than anything else we have.

## What counts

- **Public office contacts only**, as the government (or Congress's own data) publishes them for reaching the official: the official's page on its site, an official email address, a web contact form, office phones and addresses. Never a home address, and nothing from campaign sites, social media or third-party directories.
- **Each value has a source**: the page it was read from. No guessed email patterns (`first.last@town.gov` because a colleague's looks like that).
- A site that refuses automated requests is read by a person; nothing works around it.

## Format

One file per county under `data/34/contacts/`, covering the county's officials and its towns'; `legislature.yml` and `congress.yml` are generated.

```yaml
checked: 2026-12-29        # when these were last checked against their sources
sources:                   # for entries that list none
- https://www.hudsoncountynj.org/…
contacts:
- office: 34017-commissioner      # the body's own: its page, its clerk
  web: https://…
  locations:
  - label: Clerk of the Board
    address: 567 Pavonia Avenue, Jersey City, NJ 07306
    phone: (201) 795-6000
- office: 34017-commissioner
  person: kenneth-kopacz           # someone's, while they hold the office
  web: https://…                   # their page on the government's site
  email: …
  form: https://…                  # a contact form
  locations:                       # zero or more: label, address, phone, fax (an address or a phone)
  - address: …
    phone: …
  sources: [https://…]
```

Contacts are keyed by office and person, so they follow the officeholder across seats (a redrawn district) and drop out when they leave: the site shows them on current and upcoming terms only.

## Phases

1. **Done (2026-12-29)**: the format (`locations`, not `offices`, which already names elected offices), the `contacts` table, the API (each term's `contact`, the holder's, and `office.contact`, the body's own), the CSV's `email`, `phone`, `address`, `website` and `contact_form` columns, the person page's Contact section, phone and email on hover cards, and the table's links. Generated: the Legislature (`electeds contacts legislature`: 120 legislators' district offices from `ROSTER.TXT`, whose emails are all blank, and their bio pages and contact forms from the roster page) and Congress (`electeds contacts congress`: 14 members). **Left**: the Governor and Lieutenant Governor: the Governor's contact page answers automated requests with a bot check (Incapsula), so a person reads it.
2. **Hudson County, mostly done (2026-12-29)**: 90 of the 102 county and town officials, and each body's clerk, from their own sites. **Left**: Weehawken (its site answers automated requests with 403), and the seven taking office 2027-01-01, once their towns list them. To check by a person: Weehawken's Ward 2 (a search snippet of the clerk's page names Rosemary J. Lavagnino; we have Susan Morales-Jennings from 2026-07-01), and whether Anthony L. Romano is "Jr." (the county's site says so).
3. **The other 20 counties'** executives, commissioners and sheriffs.

The weekly roster check could refresh the generated files.
