This module adds a *Model selection* question type: the participant picks a
record of a model from a list, such as their country or state.

- The list holds only records the participant may read, read with their own
  access rights, and the server refuses any other record posted back. A
  question on contacts does not show a public visitor anyone's contacts.
- A question can depend on an earlier one: a state question offers only the
  states of the country chosen above it, and follows it when it changes on
  the same page.
- A question can preselect a default answer, or the participant's country or
  state from their location.
