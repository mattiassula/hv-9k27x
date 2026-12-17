# Riepilogo recupero

Ogni 20 minuti circa un'azione di GitHub legge i dati dalla Garmin Connect Personal API e li salva in `data.json`. La dashboard (`index.html`, su GitHub Pages) e il widget iPhone leggono quel file.

## Configurazione (una volta)
1. **Settings > Secrets and variables > Actions > New repository secret**: nome `GARMIN_API_KEY`, valore la chiave personale di Garmin Connect.
2. **Settings > Pages**: Source "Deploy from a branch", branch `main`, cartella `/ (root)`.
3. **Actions > Aggiorna dati Garmin > Run workflow** per il primo aggiornamento.

## Quando la chiave scade
Creane una nuova su Garmin Connect (Impostazioni > Personal API Key) e sostituisci il Secret `GARMIN_API_KEY`.

## Recupero
È una media di punteggio sonno, Body Battery al risveglio e HRV rispetto alla media settimanale (da 80% della media = 0 a 110% = 100). Non è un dato Garmin né un'indicazione medica.

Nota: il repository è pubblico, quindi chi conosce l'indirizzo può leggere `data.json`.
