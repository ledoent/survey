1. On the survey, in the *Contact* section of the *Options* tab, set *Fill in
   from the contact*.
2. On each question to fill in, set its *Contact field* in the *Contact*
   group of the question's *Options* tab, as for contact generation.

Questions are filled in by type:

- text questions from text fields, and from the name of a related record;
- single and multiple choice questions from the choices whose *Contact field
  value* matches the contact's record (a country, tags), or whose label
  matches the contact's text;
- number, date and date-time questions from fields of the same kind.

A question linked to *Parent name* is filled in with the company the contact
works for, or with the contact itself when it is the company. Odoo 20 only
flags a contact with a VAT number as a company, so a contact holding other
contacts is taken as a company too.
