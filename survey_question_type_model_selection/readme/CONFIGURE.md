On a question of type *Model selection*, in the *Answers* tab:

- **Applies to**: the model to choose a record of, for instance *Country*.
- **Domain**: which of its records to offer.
- **Depends on**: an earlier model selection question of the same survey.
  Only records linked to its answer are offered: a *State* question depending
  on a *Country* question offers the states of the chosen country. **Linked
  through** is the field making that link; it is filled in when there is only
  one. Save the survey before choosing a question added in the same edit.
- **Default answer**: a record to preselect, for instance *United States*.
- **Default from the participant's location** (countries and states): preselect
  the participant's country or state, from their IP address. This needs the
  MaxMind GeoLite2 City or Country database on the server (the
  `geoip_city_db` and `geoip_country_db` options, by default under
  `/usr/share/GeoIP/`), and `proxy_mode` behind a reverse proxy. Without them,
  the default answer applies.

A participant sees a record only if they may read it: countries and states are
readable by everyone, while a question on contacts offers a public visitor
nothing. At most 2,000 records are offered.

Since the "Applies to" and "Linked through" fields point to `ir.model` and
`ir.model.fields`, which only users with *Administration / Access Rights* can
read, this module grants read-only access to both to the *Survey / User* group
(implied by *Survey / Administrator*), so that survey editors can configure
this question type without being system administrators.
