# Crono video: tempi degli sprint con 3 telefoni

**Stato al 30/12/2026:** programma scritto e provato con video finti. Il metodo non è ancora stato provato con telefoni veri né in campo.

## 1. Obiettivo

Misurare quanto impiegano i giocatori da un punto a un altro, con un intertempo, meglio di quanto si riesca con un cronometro a mano.

- **Quando:** circa 3 giornate di test l'anno.
- **Chi:** circa 14 giocatori, 2 giri a testa, uno alla volta.
- **Percorso:** quello del test del 12/11/2026, lungo l'asse centrale del campo. Dalla linea di porta (0 m) al limite dell'area (16,5 m) e al bordo del cerchio di centrocampo (43,35 m).
- **Campo:** misure regolamentari. Il cerchio cade a 43,35 m solo se il campo è lungo 105 m (105 ÷ 2 − 9,15).
- **Orario:** sera, dalle 21:30, con i fari.
- **Precisione cercata:** ±1-2 centesimi. È una stima, da confermare con la prova dello zero (sezione 6).
- **Telefoni:** un iPhone Pro Max, un Galaxy S25 Ultra e probabilmente un Android di fascia bassa.
- **I tempi non servono subito:** si calcolano dopo, al computer.

Il metodo fallisce se i tempi non si possono verificare. Per questo ogni passaggio ha una foto e si può correggere a mano.

## 2. Come funziona

1. Tre telefoni fermi, uno per linea, filmano con la loro normale app Camera: **A** partenza, **B** intertempo, **C** arrivo.
2. Prima di ogni corsa si fanno tre fischi corti. Tutti i telefoni li registrano.
3. Il programma riconosce i fischi in ogni video e li usa per allineare gli orologi.
4. Per ogni linea trova i due fotogrammi a cavallo del passaggio. Tu clicchi il petto in entrambi.
5. Il programma calcola l'istante esatto tra i due fotogrammi e scrive il CSV.

### Il calcolo

Per ogni telefono:

- `x` = istante del passaggio nel video
- `w` = istante in cui il fischio si sente nel video
- `d` = distanza in metri tra chi fischia e il telefono
- `c` = velocità del suono in m/s: `331,3 + 0,606 × temperatura in °C`
- `k` = ritardo tra audio e immagini di quel telefono (sezione 6, prova 2)

```
istante = x − (w − k) + d / c
tempo da A a C = istante(C) − istante(A)
```

`k` è positivo se nel video il suono arriva dopo l'immagine.

A 10 °C il suono impiega 49 millesimi per 16,5 m e 129 millesimi per 43,35 m. Senza questa correzione l'errore sarebbe di 13 centesimi.

## 3. Perché questa strada

| Strada | Pro | Contro | Esito |
|---|---|---|---|
| Photo Finish Pro | Pronta, tempi subito | A pagamento, serve internet, correzione su foto non dichiarata, camera non pensata per partenze da fermo | Scartata |
| App nostra iPhone + Android | Tempi subito, tutto su misura | Camera e sincronizzazione da scrivere due volte, 99 $/anno ad Apple per installarla comodamente sugli iPhone altrui | Scartata: troppo per 3 giornate l'anno |
| **Video + computer** | Gratis, nessuna app da installare, ogni tempo verificabile | Tempi solo dopo, video pesanti da trasferire | **Scelta** |

Se un giorno servissero i tempi sul posto, conviene riconsiderare Photo Finish: ha 7 giorni di prova gratis.

## 4. Materiale

- 3 telefoni carichi, con almeno 10 GB liberi ciascuno
- 3 treppiedi con attacco per telefono
- 1 fischietto
- Metro a nastro da 50 m
- 6 coni sottili, 2 per linea, più 1 segno per la partenza
- Foglio con l'ordine di partenza
- Termometro o app meteo per la temperatura

## 5. Impostare i telefoni

### Quale telefono dove

| Linea | Telefono | Perché |
|---|---|---|
| A, partenza | Galaxy S25 Ultra | Serve al tempo totale |
| B, intertempo | Android di fascia bassa | Se sbaglia, il tempo totale resta buono |
| C, arrivo | iPhone Pro Max | Serve al tempo totale, qui si corre più forte |

### Di sera con i fari

- Con poca luce il telefono allunga la posa e l'immagine viene mossa. Se l'app lo permette, imposta un **tempo di posa di 1/250 o più veloce**.
- I fari possono far sfarfallare l'immagine. Non è un problema se il petto si distingue.
- Non puntare il telefono verso un faro.
- Se l'iPhone o l'S25 danno immagini troppo mosse, prova Blackmagic Camera, app gratuita con controlli manuali. Va poi rifatta la prova 2.

I nomi dei menu possono cambiare con la versione del sistema.

### iPhone

- Impostazioni → Fotocamera → Registra slow motion → **1080p a 120 fps**. In campo si usa la modalità Slow motion.
- Se si usa la modalità Video: **1080p a 60 fps**, con FPS automatici disattivati.
- Obiettivo 1x, non grandangolo.
- Tieni premuto sull'inquadratura finché compare **Blocco AE/AF**.
- Impostazioni → Foto → Trasferisci su Mac o PC → **Mantieni originali**.

### Android

- **S25 Ultra:** modalità Video Pro, 1080p a 60 fps, posa 1/250. Se una di queste voci manca, usa Video normale a 1080p e 60 fps.
- **Fascia bassa:** modalità Video normale, 1080p. Scegli 60 fps se c'è, altrimenti 30.
- **Evita lo slow motion:** alcuni telefoni lo salvano senza audio o già rallentato.
- Obiettivo 1x, messa a fuoco ed esposizione bloccate, stabilizzazione disattivata se possibile.

### Tutti

- Modalità aereo o Non disturbare: una chiamata può interrompere il video.
- Stessa modalità e stesse impostazioni in tutte le prove e in campo.

60 fps possono bastare perché il programma calcola l'istante tra due fotogrammi. 30 fps si accettano solo sulla linea B.

## 6. Prove prima del test vero

Falle in quest'ordine. Se una fallisce, fermati lì.

### Prova 1: il file è buono?

1. Con ogni telefono, filma per 10 secondi un orologio con i secondi, parlando.
2. Trasferisci il video sul Mac (sezione 8).
3. Nel Terminale:

```sh
ffprobe -v error -show_entries stream=codec_type,codec_name,width,height,avg_frame_rate,duration -of compact=p=0 video.mov
```

Il file va bene se:

- c'è una riga `codec_type=video` e una `codec_type=audio`;
- `avg_frame_rate` è vicino a 60 o 120 (`120/1` vuol dire 120). Vicino a 30 va bene solo per la linea B;
- `duration` è circa 10 secondi. Se è 20 o 40, il video è stato rallentato: cambia modalità.

### Prova 2: ritardo tra audio e immagini

Ogni telefono può registrare l'audio leggermente in anticipo o in ritardo rispetto alle immagini. Con telefoni diversi questo errore finisce nel tempo, quindi va misurato.

1. Con ogni telefono, a 1 metro, filma 10 battiti di mani netti, uno al secondo.
2. Ripeti in un secondo video, per controllare che il ritardo resti uguale.
3. Il programma confronta suono e contatto delle mani, toglie i 3 millesimi che il suono impiega a fare 1 metro e ricava `k`.

Falla **di sera, con le luci del campo**: la posa cambia con la luce e sposta leggermente il risultato.

Va bene se i due video dello stesso telefono danno valori entro 5 millesimi: se la differenza è maggiore il programma avvisa e lo scrive nelle note dei risultati. Va rifatta se cambia il telefono, la modalità video o il sistema operativo.

### Prova 3: prova dello zero

È la prova che dice se il metodo funziona. Falla in campo, di sera.

1. Metti i 3 telefoni sulla **stessa linea**, uno dietro l'altro, a 4, 5 e 6 metri dalla corsia. Quelli davanti più bassi, così non coprono gli altri.
2. Fai tre fischi, poi una persona passa di corsa. Ripeti 10 volte.
3. Tutti i telefoni vedono lo stesso passaggio, quindi le differenze dovrebbero essere zero. Il programma confronta i telefoni a due a due e vuole almeno 5 passaggi completi per ogni coppia.

| Risultato | Cosa fare |
|---|---|
| Tutte le differenze entro 2 centesimi, media entro 1 | Si va in campo |
| Media oltre 1 centesimo, ma sempre simile | Rifare la prova 2: `k` è sbagliato |
| Differenze sparse oltre 2 centesimi | Controllare fischio, allineamento e luce. Se resta così, il metodo non basta |

## 7. In campo

### Preparare le linee

Si corre lungo l'asse centrale del campo, verso il centro.

1. **A, 0 m:** linea di porta. Un cono a destra e uno a sinistra della corsia.
2. **B, 16,5 m:** limite dell'area di rigore. Due coni sulla riga.
3. **C, 43,35 m:** bordo del cerchio di centrocampo. **Non seguire la riga del cerchio, che curva:** a 5 m di lato si allontana di 1,5 m. Metti i due coni alla stessa distanza dalla linea di metà campo (9,15 m se il campo è lungo 105 m).
4. **Controlla B e C con il metro a nastro partendo da A.** Contano le distanze misurate, non le righe. Se C non è a 43,35 m, spostalo oppure scrivi la distanza vera.
5. **Partenza:** un segno dentro la porta, 1 m prima della linea A. Lo stesso per tutti. Il giocatore parte da fermo e può fare un passo prima della linea.

```
        rete
   +-------------+
   |      x      |   partenza, 1 m prima della linea
  [palo]--o--------o--[A]-[palo]      A, 0 m: telefono DENTRO la porta
          |  corsia                      + fischietto a 1 m
          |
  --------o--------o------[B]----     B, 16,5 m: limite dell'area
          |
          |
          o        o      [C]         C, 43,35 m: bordo del cerchio
          v
     centrocampo
```

### Mettere i telefoni

1. Tutti dallo stesso lato, in orizzontale, all'altezza del petto (1,10-1,20 m).
2. **Telefono A dentro la porta**, subito all'interno del palo, a circa 3 m dal giocatore. Fuori dalla porta il palo coprirebbe proprio la linea. L'altro palo, sullo sfondo, aiuta ad allinearsi.
3. **Telefoni B e C** a circa 5 m dalla corsia.
4. Ogni telefono deve stare **sul prolungamento della sua linea**. Controllo: nell'inquadratura il cono vicino e quello lontano devono essere sulla stessa verticale, al centro.
5. Questo controllo è il più importante: se i coni sono allineati, non conta se il giocatore passa più vicino o più lontano.
6. Blocca fuoco ed esposizione. Da qui in poi non toccare più i treppiedi.
7. Misura la distanza tra il punto dove si fischia e ciascun telefono. Chi fischia sta **a 1 metro dal telefono A** e non si sposta.

### Per ogni giro

1. Avvia la registrazione sui 3 telefoni **a pochi secondi l'uno dall'altro** e lasciala andare per tutto il giro. Se uno si ferma prima, il programma usa questa vicinanza per abbinare i fischi giusti.
2. Di' ad alta voce data e numero del giro.
3. Per ogni giocatore:
   1. Di' il nome ad alta voce.
   2. Fai **tre fischi corti e secchi**.
   3. Entro 30 secondi il giocatore parte quando vuole, da fermo, dal segno dentro la porta.
   4. Corre fino a ben oltre la linea C.
   5. Torna indietro **alle spalle dei telefoni**, mai davanti.
4. Ferma le registrazioni solo a fine giro.
5. Se una prova va ripetuta, segnalo sul foglio e rifai anche i fischi.

Il tempo parte quando il **petto supera la linea A**, non al fischio. Il tempo di reazione quindi non conta.

### Da scrivere sul foglio

- Data, ora, temperatura, vento, terreno
- Distanze misurate, comprese quelle dal fischietto ai telefoni
- Quale telefono era in A, B e C
- Ordine di partenza di ogni giro, con prove ripetute e note

## 8. Trasferire i video

Serve il **file originale**.

- **iPhone:** cavo e app Acquisizione Immagine sul Mac. Con AirDrop, attiva prima Opzioni → Tutti i dati delle foto.
- **Android:** cavo oppure Google Drive.
- **Mai WhatsApp o Telegram come video:** comprimono e cambiano i fotogrammi.
- Non tagliare e non modificare i video sul telefono.

Sul Mac, una cartella per giornata:

```
sessioni/2027-01-20/
  sessione.json
  calibrazione/   s25-ultra-1.mp4  s25-ultra-2.mp4  android-1.mp4 ...
  giro1/          A.mov  B.mov  C.mov
  giro2/          A.mov  B.mov  C.mov
```

I video dei battiti di mani hanno il nome del telefono scritto in `sessione.json`, poi `-1` e `-2`.

Esempio di `sessione.json`:

```json
{
  "data": "2027-01-20",
  "temperatura": 10,
  "distanze_linee": { "A": 0, "B": 16.5, "C": 43.35 },
  "distanze_fischio": { "A": 1.0, "B": 16.5, "C": 43.35 },
  "telefoni": { "A": "s25-ultra", "B": "android", "C": "iphone-pro-max" },
  "ordine": {
    "giro1": ["Rossi", "Bianchi"],
    "giro2": ["Bianchi", "Rossi"]
  }
}
```

Per la **prova dello zero** si usa la stessa struttura, con tre differenze:

- in `distanze_linee` tutti i valori sono 0;
- in `ordine` c'è un solo giro, per esempio `"zero": ["1", "2", "3"]`, un numero per passaggio;
- i tre video stanno nella cartella `zero/`.

Video, nomi e tempi restano sul Mac. Non vanno in un repository pubblico.

## 9. Il programma

### Usarlo

La prima volta, dal Terminale:

```sh
git clone https://github.com/marcocipriani/crono-video.git
cd crono-video
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
```

Poi, per ogni giornata:

```sh
.venv/bin/python -m crono controlla sessioni/2027-01-20   # i video vanno bene?
.venv/bin/python -m crono apri sessioni/2027-01-20        # pagina per i clic
.venv/bin/python -m crono zero sessioni/2027-01-20-zero   # esito della prova dello zero
```

`apri` mostra una pagina con cinque passi:

1. **Battiti:** per ogni battito, il primo fotogramma in cui le mani si toccano.
2. **Fischi:** controlla che fischi e giocatori corrispondano. Togli quelli in più.
3. **Linee:** clicca il cono vicino e quello lontano di ogni video. Dopo un urto al treppiede scegli «dal giocatore N»: la pagina va al suo fischio e lì disegni la nuova linea. «Per tutto il giro» sostituisce tutte le linee di quel video.
4. **Passaggi:** clicca il centro del petto in due fotogrammi, uno prima e uno dopo la linea, poi Invio. Con M segni un passaggio mancante. Un clic prima del fischio del giocatore, o dopo il fischio successivo, viene rifiutato: è il passaggio di un altro.
5. **Risultati:** controlla i tempi e salva CSV e foto.

Per spostarsi nel video: frecce per un fotogramma, Maiuscole + frecce per 10, Pag↑ e Pag↓ per 5 secondi. Tieni aperta una sola pagina alla volta sulla stessa giornata.

I clic si salvano da soli: puoi chiudere e riprendere quando vuoi. La ricerca automatica dei passaggi richiede circa 10 secondi a giocatore e va avanti mentre lavori. Riparte da sola se cambi una linea o i fischi.

Se sostituisci un video dopo aver già cliccato, alla riapertura il programma mette i vecchi clic in un file `marcature-data-ora.json`, toglie quelli che non valgono più e ti dice quali video rifare.

La cartella nascosta `.cache` dentro la giornata contiene i fotogrammi già estratti e può arrivare a circa 1 GB. A lavoro finito si può cancellare.

Per controllare il programma dopo una modifica: `./run-tests.sh`

Servono Python 3 e `ffmpeg`, più Node solo per i test della pagina. Provato su macOS con Python 3.15 e ffmpeg 9.1.

### Cosa fa

1. **Controlla i file:** audio presente, fotogrammi al secondo, durata. Se qualcosa non va, si ferma e spiega.
2. **Calcola `k`** dai video dei battiti di mani. Il contatto delle mani si conferma con un clic.
3. **Trova i fischi** nel video che ne contiene di più e li cerca negli altri due per somiglianza del suono. Mostra l'elenco: si possono togliere quelli falsi.
4. **Abbina** il fischio numero N al giocatore numero N dell'ordine. Se i numeri non tornano, lo segnala e non indovina.
5. **Chiede la linea:** due clic per video, sul cono vicino e su quello lontano.
6. **Trova i passaggi:** dopo ogni fischio cerca il primo movimento attraverso la linea, prima in A, poi in B, poi in C.
7. **Mostra i due fotogrammi** a cavallo della linea. Un clic sul petto in ciascuno. Si può andare avanti e indietro di un fotogramma.
8. **Calcola i tempi** e salva i risultati.

Con 14 giocatori, 2 giri e 3 linee sono 84 passaggi, cioè 168 clic.

### Cosa produce

- `risultati.csv`: giro, ordine, atleta, tempo 0-16,5, tempo 16,5-43,35, totale, velocità medie in km/h, note. Separatore punto e virgola, decimali con la virgola.
- `marcature.json`: tutti i clic, per correggere un passaggio senza rifare il resto.
- `foto/`: un'immagine per ogni passaggio, con la linea disegnata.

I tempi si mostrano al centesimo e si conservano al millesimo.

### Regole per chi lo modifica

- Usare l'istante reale di ogni fotogramma scritto nel file, non `numero ÷ fps`: i telefoni non tengono un ritmo perfetto.
- Non caricare in memoria i video interi: possono pesare diversi GB.
- Non modificare mai i video originali.
- Un passaggio mancante lascia il tempo vuoto, non stimato.
- Test obbligatorio, già presente: tre video finti, con fischi e passaggi a istanti noti e orologi sfasati. I tempi calcolati devono tornare entro 2 millesimi.

## 10. Da dove viene l'errore

Stime da calcoli, non misure. Di sera, con il telefono di fascia bassa, l'intertempo sarà probabilmente meno preciso del totale.

| Fonte | Errore stimato | Come si riduce |
|---|---|---|
| Clic sul petto, a 8 m/s | 2-3 millesimi ogni 2 cm | Cliccare sempre lo stesso punto |
| Clic sul petto alla linea A | circa 6 millesimi ogni 2 cm, perché si va più piano | Partire 1 m prima della linea |
| Ritardo tra audio e immagini | può valere decine di millesimi se ignorato | Prova 2 |
| Riconoscimento del fischio | 1-3 millesimi | Tre fischi secchi, silenzio intorno |
| Distanza dal fischietto | 3 millesimi ogni metro sbagliato | Metro a nastro |
| Vento e temperatura | fino a 3 millesimi | Segnare la temperatura |
| Orologi dei telefoni | fino a 3 millesimi al minuto | Fischiare prima di ogni corsa |
| Lettura dell'immagine dall'alto in basso | 2-5 millesimi | Stessa altezza e stessa inquadratura per tutti |

Due giocatori separati da meno di 2 centesimi vanno considerati **pari**.

## 11. Problemi possibili

| Problema | Rimedio |
|---|---|
| Immagini mosse o che sfarfallano sotto i fari | Posa più veloce (sezione 5). Provare prima con le luci del campo |
| Il fischio non si sente bene in C | Fischietto più forte, vento a favore |
| Altri fischi in campo | Tre fischi ravvicinati sono riconoscibili; quelli falsi si tolgono a mano |
| Treppiede urtato | Segnarlo sul foglio; ridisegnare la linea da quel punto |
| Telefono fermo a metà giro | Gli altri due restano validi: si perde solo quella linea |
| Spazio insufficiente | Un iPhone a 1080p e 120 fps usa circa 170 MB al minuto |

## 12. Decisioni e dubbi

Deciso il 30/12/2026:

- **Partenza:** da fermo, dentro la porta, 1 m prima della linea, con un passo di margine. Il tempo parte quando il petto supera la linea.
- **Linee:** porta, limite dell'area, bordo del cerchio di centrocampo.
- **Orario:** sera, con i fari.

Ancora da verificare:

- [ ] Lunghezza vera del campo e posizione della linea C.
- [ ] Modello dell'Android di fascia bassa e fotogrammi al secondo che registra davvero.
- [ ] Qualità delle immagini sotto i fari.
- [ ] Come si era partiti il 12/11. Se il cronometro partiva da fermo, i tempi vecchi e nuovi non sono confrontabili.

## 13. Prossimi passi

1. Fare la prova 1 con tutti e tre i telefoni.
2. Fare le prove 2 e 3 in campo, di sera.
3. Se il programma non trova bene i passaggi, ritarare le tre soglie in cima a `crono/detect.py`.
4. Usarlo in un allenamento, con pochi giocatori.
5. Fare il test vero.

## 14. Fuori dal progetto, per ora

- Tempi in diretta sul campo.
- Riconoscimento automatico del petto. Da valutare se i 168 clic pesano.
- Più giocatori insieme.
- **Collegamento a calcio-chigi.** Quando servirà: la tabella `crono_chigio_tests` accetta solo test con esattamente 14 risultati, e lo script `import-crono-chigio.mjs` ha la data del 12/11/2026 fissa. Vanno cambiati entrambi. I tempi lì sono in centesimi interi: `first` è il totale del giro 1, `split` e `total` sono del giro 2.

## 15. Fonti

- Test precedente: `calcio-chigi/docs/crono-chigio.md`
- Photo Finish: [App Store](https://apps.apple.com/it/app/id6477607305), [FAQ](https://www.photofinish-app.com/en/faq)
