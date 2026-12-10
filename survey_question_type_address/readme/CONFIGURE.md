On an address question, the *Answers* tab sets:

- **Default country**: where an unanswered address starts. The company's
  country by default.
- **Ask for the country**: off, every answer is in the default country and the
  country is not shown.
- **Country from the participant's location**: start in the participant's
  country, from their IP address. This needs a GeoIP database on the server;
  without one, the default country applies.
- **Same as**: an earlier address question this one can copy.
- **Browser autofill**: mark the participant's own address as their billing or
  shipping address. Leave another party's address as *Another address*.
- **Suggest addresses**: off by default.

**Address suggestions.** What the participant types in the street is sent, by
the Odoo server, to the Photon service at the address in the system parameter
`survey_question_type_address.photon_url`. The default is the public instance,
`https://photon.komoot.io`, run by komoot for fair use with no guarantee of
service; it often takes a few seconds to answer. For speed and volume, or to
keep addresses inside your own infrastructure, run
your own Photon server (see [Photon](https://github.com/komoot/photon); country
extracts are published) and point the parameter at it.

Answers are cached for 24 hours in each Odoo worker, for each database and
service address. Calls are limited to 30 a minute for each participant and 300
a minute for each worker. Anyone can start a new answer on a public survey, so
there the participant limit is easy to get around; the worker limit is what
protects the service. Suggestions fail quietly: if the service does not answer,
the participant types the address.

The suggestions show the attribution "© OpenStreetMap contributors", which
OpenStreetMap's licence (ODbL) requires.
