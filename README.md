# gsis-ked-logs-util

**[English version](README.en.md)**

Βιβλιοθήκη Python για την υπηρεσία στοιχείων πολίτη του **ΚΕΔ / ΑΑΔΕ-ΓΓΠΣ**
(`paCitizenDataRestService`, λειτουργία `getCitizenData`). Με το ΑΦΜ ενός
πολίτη επιστρέφει τα στοιχεία του, μαζί με το **`grId`**.

Προέρχεται από την παραγωγική υλοποίηση της ενσωμάτωσης ΚΕΔ σε δημόσια
διαδικτυακή πύλη. Δεν εξαρτάται από κάποιο framework: χρειάζεται μόνο
`requests` και μπορεί να χρησιμοποιηθεί από Django, Flask, FastAPI ή απλά
scripts.

## Τι κάνει

- Στέλνει `POST /getCitizenData` με HTTP Basic auth και το υποχρεωτικό
  `auditRecord`, με μοναδικό `auditTransactionId` σε κάθε κλήση.
- Ελέγχει το ΑΦΜ (9 ψηφία, ψηφίο ελέγχου) πριν από την κλήση.
- Επαναλαμβάνει την κλήση σε 5xx, timeout και σφάλμα σύνδεσης, με
  exponential backoff. Τα 4xx δεν επαναλαμβάνονται.
- Σηκώνει `KedServiceError` όταν το ΚΕΔ απαντά 200 με συμπληρωμένο
  `errorRecord`.
- Καλεί ένα callback `on_audit` σε κάθε κλήση, επιτυχή ή αποτυχημένη, ώστε να
  κρατάτε audit trail στη δική σας βάση.
- Δεν γράφει ποτέ στα logs ΑΦΜ, credentials ή στοιχεία από την απάντηση.
- Περιλαμβάνει stub client για tests (`gsis_ked_logs_util.testing`).

## Προαπαιτούμενα

- Python 3.9 ή νεότερη.
- **Διαπιστευτήρια από το ΚΕΔ** (username/password) για το περιβάλλον pilot
  και, χωριστά, για το παραγωγικό. Δίνονται από το ΚΕΔ μετά από αίτηση του
  φορέα σας, μαζί με την έγκριση της χρήσης της υπηρεσίας.
- Ένα αναγνωριστικό φορέα/υπηρεσίας για το πεδίο `auditUnit`, συμφωνημένο με
  το ΚΕΔ.

| Περιβάλλον | URL |
|---|---|
| Pilot | `https://test.gsis.gr/esbpilot/paCitizenDataRestService` (`PILOT_BASE_URL`) |
| Παραγωγή | `https://ked.gsis.gr/esb/paCitizenDataRestService` (`PRODUCTION_BASE_URL`) |

## Εγκατάσταση

```bash
pip install gsis-ked-logs-util   # https://pypi.org/project/gsis-ked-logs-util/
# ή απευθείας από το αποθετήριο
pip install git+https://github.com/ThePixelocracy/gsis-ked-logs-util.git
```

## Χρήση

```python
import os
from gsis_ked_logs_util import (
    KedCitizenDataClient,
    KedRequestError,
    PILOT_BASE_URL,
)

with KedCitizenDataClient(
    base_url=os.environ.get("KED_BASE_URL", PILOT_BASE_URL),
    username=os.environ["KED_USERNAME"],
    password=os.environ["KED_PASSWORD"],
    audit_unit="my-ministry/my-service",
) as ked:
    try:
        result = ked.get_citizen_data(afm, user_ip=client_ip)
    except KedRequestError as exc:
        ...  # π.χ. HTTP 502 προς τον δικό σας χρήστη
    else:
        if result.gr_id is None:
            ...  # το ΚΕΔ μπορεί να απαντήσει χωρίς grId
        print(result.gr_id)
```

> **Από πού έρχεται το ΑΦΜ.** Πάρτε το από αυθεντικοποιημένη πηγή, για
> παράδειγμα από τα claims του gov.gr OIDC login του πολίτη. Μη δέχεστε ΑΦΜ
> από ελεύθερο πεδίο φόρμας ή από body αιτήματος χωρίς ισχυρή αυθεντικοποίηση
> του καλούντος.

### Παράμετροι του client

| Παράμετρος | Προεπιλογή | Περιγραφή |
|---|---|---|
| `base_url` | — | URL της υπηρεσίας, υποχρεωτικά `https` |
| `username`, `password` | — | Διαπιστευτήρια ΚΕΔ |
| `audit_unit` | — | Τιμή του `auditUnit` |
| `timeout` | `30` | Δευτερόλεπτα ανά προσπάθεια |
| `retries` | `3` | Συνολικές προσπάθειες (`1` = χωρίς επανάληψη) |
| `backoff` | `2` | Αναμονή `backoff ** (προσπάθεια - 1)` δευτερόλεπτα |
| `on_audit` | `None` | Callback με `AuditEvent` σε κάθε κλήση |
| `raise_on_error_record` | `True` | `KedServiceError` αν υπάρχει `errorRecord` |
| `session` | νέο | Δικό σας `requests.Session` (proxy, CA bundle) |

### Ποια στοιχεία ζητούνται

Το `CitizenDataFlags` ορίζει ποιες ομάδες στοιχείων ζητούνται. Η προεπιλογή
αντιστοιχεί στο αίτημα που λειτουργεί σήμερα στην παραγωγή (`grId`, ΑΦΜ,
ΑΜΚΑ, ΑΔΤ κ.λπ.). Σύμφωνα με την αρχή της ελαχιστοποίησης δεδομένων (ΓΚΠΔ,
άρθρο 5 παρ. 1 στοιχ. γ), ζητήστε μόνο ό,τι χρειάζεστε:

```python
from gsis_ked_logs_util import CitizenDataFlags

result = ked.get_citizen_data(afm, user_ip=ip, flags=CitizenDataFlags.grid_only())
```

Δοκιμάστε πρώτα στο pilot ότι το ΚΕΔ δέχεται τον συνδυασμό που επιλέξατε.

### Audit trail

```python
def save_audit(event):
    AuditLog.objects.create(          # το δικό σας model
        id=event.record.transaction_id,  # ίδιο id με αυτό που έλαβε το ΚΕΔ
        protocol=event.record.protocol,
        user_id=event.record.user_id,
        ip_address=event.record.user_ip,
        is_successful=event.success,
        status_code=event.status_code,
    )

ked = KedCitizenDataClient(..., on_audit=save_audit)
```

Το `transaction_id` είναι αυτό που στάλθηκε στο ΚΕΔ ως `auditTransactionId`,
οπότε μια εγγραφή σας αντιστοιχίζεται με τα logs του ΚΕΔ. Αν το callback
σηκώσει εξαίρεση, αυτή καταγράφεται και αγνοείται, ώστε μια προβληματική
βάση audit να μην κρύβει την απάντηση του ΚΕΔ.

### Σφάλματα

| Εξαίρεση | Πότε |
|---|---|
| `InvalidAfmError` | Μη έγκυρο ΑΦΜ, πριν από οποιαδήποτε κλήση |
| `KedHTTPError` | 4xx, ή 5xx μετά από όλες τις προσπάθειες, ή απάντηση που δεν είναι JSON |
| `KedTimeoutError` | Timeout μετά από όλες τις προσπάθειες (`status_code=408`) |
| `KedConnectionError` | Αποτυχία σύνδεσης μετά από όλες τις προσπάθειες |
| `KedServiceError` | HTTP 200 με συμπληρωμένο `errorRecord` |
| `KedConfigurationError` | Λείπουν ρυθμίσεις ή το URL δεν είναι `https` |

Όλες κληρονομούν από `KedError`. Οι εξαιρέσεις κλήσης κληρονομούν από
`KedRequestError` και έχουν `status_code` και `response_data`. Το
`response_data` μπορεί να περιέχει προσωπικά δεδομένα: μην το γράφετε στα logs
χωρίς απόκρυψη.

## Πρότυπο: one-time token αντί για το grId

Αν το `grId` πρέπει να φτάσει σε άλλο σύστημα, για παράδειγμα σε iframe ή σε
εφαρμογή τρίτου, μην το περνάτε από τον browser. Το πρότυπο που
χρησιμοποιείται στην παραγωγή:

1. `POST /generate-token`: ο server σας καλεί το ΚΕΔ, αποθηκεύει το αποτέλεσμα
   με ένα τυχαίο token (`secrets.token_urlsafe(32)`) και λήξη (π.χ. 30 λεπτά)
   και επιστρέφει μόνο το token.
2. `POST /exchange-token`: το σύστημα-παραλήπτης ανταλλάσσει το token μία
   φορά. Ο server το κλειδώνει (`SELECT ... FOR UPDATE`), το μαρκάρει ως
   χρησιμοποιημένο και επιστρέφει το `grId`.

Δείτε το [`examples/django_ott.py`](examples/django_ott.py). Αποθηκεύετε
**μόνο** όσα στοιχεία χρειάζεστε (π.χ. το `grId`) και όχι όλη την απάντηση, και
διαγράφετε περιοδικά τα tokens που έχουν λήξει ή χρησιμοποιηθεί.

## Tests

```bash
pip install -e '.[test]'
pytest
```

Για τα tests της δικής σας εφαρμογής:

```python
from gsis_ked_logs_util.testing import StubKedCitizenDataClient

stub = StubKedCitizenDataClient(gr_id="0000000")   # ή gr_id=None, ή error=...
```

Μην ενεργοποιείτε το stub μέσω ρύθμισης σε παραγωγικό περιβάλλον. Ένα stub
που απαντά για κάθε πολίτη ξεχνιέται εύκολα ανοιχτό.

## Ασφάλεια

Δείτε το [SECURITY.md](SECURITY.md).

## Άδεια

[EUPL-1.2](LICENSE)
