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
extracts are published) and point the parameter at it. Calls are cached and
limited per participant and per worker, and suggestions fail quietly: if the
service does not answer, the participant types the address.

The suggestions show the attribution "© OpenStreetMap contributors", which
OpenStreetMap's licence (ODbL) requires.
