Connects the **Address** question type (`survey_question_type_address`) with
contact generation and prefill (`survey_contact_generation`,
`survey_contact_prefill`). It installs on its own when they are all installed.

- An address question can be linked to the contact field **Complete
  Address**. A generated contact then gets the whole answer, written to its
  street, street 2, city, ZIP, state and country, including the contact a
  node opens, such as a trade reference.
- A known contact's survey starts with the address filled in from their
  record. An address that can copy another one linked to the same field
  starts as a copy, its "Same as" box ticked.
