Adds an **Address** question type to surveys: one compact block that asks for
a whole postal address, instead of a separate question for each of street,
city, state, postal code and country.

- **The layout follows the country.** The fields come in the country's own
  order, read from its address format (City · State · ZIP code in the United
  States, Postal code · City in Germany), with its labels (State, Province,
  County; ZIP code, Postcode, Postal code) and its required parts. A state is a
  list of the country's states, offered only where the country uses them.
- **Browser autofill.** Every field carries its `autocomplete` token, so the
  participant's browser can fill the whole block from a saved address in one
  step. Each address question is its own autofill section, so a bank's or a
  reference's address is not filled with the participant's own.
- **"Same as".** An address can offer "Same as *an earlier address*", ticked by
  default, which hides its fields and copies the earlier answer.
- **Address suggestions, optional.** Suggestions can be turned on per question.
  As the participant types the street, matching addresses are offered;
  choosing one fills in every field, all still editable, and a postal code
  typed with no city fills in the city and state. Suggestions come from
  [Photon](https://photon.komoot.io), an open-source address search built on
  OpenStreetMap data: no API key and no cost, or your own Photon server.
- The answer is stored part by part (street, street 2, city, state, postal
  code, country) as well as formatted, for the results page, printing and the
  backend.
