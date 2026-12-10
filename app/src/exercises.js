export const exercises = {
  'array-indexing': {
    label: 'Array indexing',
    starterCode: `# Five consecutive ECG measurements (mV)
ecg = [0.1, 0.3, 0.8, 0.4, 0.2]

# Get the third measurement
measurements = ecg[3]

print("Third ECG measurement:", third_measurement)
`,
exercisePrompt: 'Få programmet til at udskrive den tredje ECG-måling.',
verificationCriteria: [
  'Programmet skal hente den tredje ECG-måling fra listen ecg.',
  'Programmet skal bruge det korrekte Python-listeindeks, som er indeks 2.',
  'Den hentede måling skal have værdien 0.8.',
  'Programudskriften skal indeholde: Third ECG measurement: 0.8.',
  'Den hentede måling skal udskrives.',
  'Programmet skal kunne køres uden fejl.'
    ],
teacherNotes: {
  concept: 'Lister i Python er nulindekseret: den første plads har nummer 0, så den tredje måling ligger ikke på plads 3.',
  knownIssues: [
    'Navnet på variablen, hvor målingen gemmes, er ikke det samme som navnet i linjen, der udskriver. Det giver en fejlmeddelelse, når programmet køres.',
    'Indekset i linjen, der henter målingen, vælger den fjerde måling i stedet for den tredje, fordi Python tæller fra 0.',
    'Eleven vil typisk støde på fejlmeddelelsen først og først bagefter opdage, at værdien er forkert.',
  ],
  hintLadder: [
    'Bed eleven køre programmet og beskrive med egne ord, hvad der sker, og hvad fejlmeddelelsen siger.',
    'Spørg, hvilket navn fejlmeddelelsen nævner, og bed eleven sammenligne den linje, hvor målingen gemmes, med den linje, hvor den udskrives.',
    'Når programmet kører: spørg, hvilken værdi eleven forventer at se, og hvilken værdi der faktisk bliver udskrevet.',
    'Spørg, hvordan Python nummererer pladserne i en liste, og hvilket nummer den første plads har.',
    'Bed eleven pege på linjen, der henter målingen, og tælle sig frem i listen med Pythons nummerering for at finde ud af, hvilket nummer den tredje måling har.',
  ],
},
explanation:
  'Dit mål er at få programmet til at vise den tredje ECG-måling.',
  },
  'for-loops': {
    label: 'For loops',
    starterCode: `# Five EMG measurements (mV)
EMG = [0.2, 0.4, 0.6, 0.3, 0.5, 0.6]
  
# Calculate the sum of all measurements
total = 0

for i in range (3) :
  total = total + eng [i]
  
print ("Total EMG:" , totals)
    `,

    exercisePrompt: 'Få programmet til at beregne summen af alle EMG-målinger.',
    explanation: 'Dit mål er at få programmet til at beregne summen af alle EMG-målinger.',
    verificationCriteria: [
    'Programmet skal beregne summen af alle målinger i EMG-listen.',
    'Programmet skal medtage alle seks værdier: 0.2, 0.4, 0.6, 0.3, 0.5 og 0.6.',
    'Den beregnede sum skal være 2.6.',
    'Programudskriften skal indeholde: Total EMG: 2.6.',
    'Programmet skal kunne køres uden fejl.',
    'Løsningen skal behandle alle målinger og ikke kun en delmængde.',
    'Forskellige korrekte løkkeimplementeringer accepteres, herunder at gå direkte gennem listen eller bruge range(len(EMG)).'
    ],
    teacherNotes: {
      concept: 'En for-løkke gentager en blok kode et bestemt antal gange. Antallet af gentagelser skal passe til antallet af elementer i listen, hvis alle skal tælles med.',
      knownIssues: [
        'Navnet på listen i løkken er stavet anderledes end der, hvor listen oprettes. Python skelner mellem store og små bogstaver.',
        'Navnet på summen i udskriftslinjen er ikke det samme som navnet, der bruges i løkken.',
        'Løkken kører kun et fast, for lavet antal gange, så ikke alle målinger bliver talt med.',
        'Kommentaren siger fem målinger, men listen har seks. Hvis eleven undrer sig, så lad eleven selv tælle listen. Afslør ikke den rigtige sum.',
        'Flere løsninger er korrekte, fx at tælle listens længde eller at gå direkte gennem listen. Accepter enhver løsning, der tæller alle målinger med.',
      ],
      hintLadder: [
        'Bed eleven køre programmet og fortælle, hvad fejlmeddelelsen siger.',
        'Tag ét navn ad gangen: spørg, hvilket navn fejlmeddelelsen nævner, og bed eleven sammenligne stavemåden med der, hvor navnet bliver oprettet.',
        'Når programmet kører uden fejl: bed eleven lægge tallene i listen sammen i hovedet og sammenligne med det, programmet udskriver.',
        'Spørg, hvor mange gange løkken kører, og hvor mange målinger listen har.',
        'Spørg, hvad i løkkens første linje bestemmer antallet af gentagelser, og om eleven kan få programmet til selv at finde antallet af målinger i stedet for at skrive et fast tal.',
      ],
    },
    explanation: 'Dit mål er at få programmet til at beregne summen af alle EMG-målinger.',
  },
  'conditional-statements': {
    label: 'Conditional statements',
    starterCode: `# EMG measurement (mV)
emg = 0.7

# Threshold for high muscle activity
threshold = 0.5

# Check muscle activity
if emg < threshold:
    print("High muscle activity")
else:
    print("Low muscle activity")`,
    exercisePrompt: 'Få programmet til at udskrive "High muscle activity", når EMG-målingen er over grænsen.',
    verificationCriteria: [
    'Programmet skal sammenligne EMG-målingen med grænsen.',
    'Programmet skal bruge en betingelse, der korrekt identificerer, når emg er større end threshold.',
    'Programmet skal udskrive "High muscle activity", når emg er over grænsen.',
    'Programmet skal udskrive "Low muscle activity", når emg er mindre end eller lig med grænsen.',
    'Programmet skal bruge den korrekte betingede logik i stedet for blot at udskrive en fast besked.',
    'Programmet skal kunne køres uden fejl.'
    ],
    teacherNotes: {
  concept: 'En if/else-sætning vælger en gren ud fra, om betingelsen er sand. Sammenligningstegn som større end og mindre end giver modsatte resultater.',
  knownIssues: [
    'Programmet kører uden fejl, men udskriver den forkerte besked, fordi sammenligningen i betingelsen går den modsatte vej af det, opgaven beder om.',
    'Hvis eleven i stedet bytter de to beskeder, bliver outputtet rigtigt for netop denne værdi, men logikken passer stadig ikke til opgaven. Spørg, hvad der sker, hvis målingen ændres til en anden værdi.',
    'Eleven kan tro, at fejlen er i tallene eller i beskederne, selvom den ligger i selve sammenligningen.',
  ],
  hintLadder: [
    'Bed eleven køre programmet og sige, hvad der udskrives, og om det er det, eleven forventer.',
    'Spørg, hvilke værdier målingen og grænsen har, og om målingen er over eller under grænsen.',
    'Bed eleven læse betingelsen i if-linjen op med ord og sige, hvornår den er sand.',
    'Spørg, hvilken af de to beskeder programmet vælger, og om det er den, opgaven beder om.',
    'Bed eleven pege på sammenligningstegnet i betingelsen og sige, om det betyder større end eller mindre end, og om det passer til opgaven.',
  ],
},
    explanation: 'Dit mål er at få programmet til at udskrive "Høj muskelaktivitet", når EMG-målingen er over grænsen.',
  },
}
export const exercisesByCategory = {
  'array-indexing': [
    exercises['array-indexing'],
    {
      label: 'Flerdimensional ECG-indeksering',
      starterCode: `# Two ECG recordings
ecg = [
    [0.1, 0.3, 0.8, 0.4, 0.2],
    [0.2, 0.4, 0.7, 0.5, 0.3],
]

measurement = ecg[1][0]
print("Measurement:", measurement)
`,
      exercisePrompt: 'Udskriv den tredje måling fra den anden ECG-optagelse.',
      verificationCriteria: [
      'Programmet skal hente en måling fra den anden ECG-optagelse.',
      'Programmet skal bruge det korrekte ydre listeindeks, som er indeks 1.',
      'Programmet skal hente den tredje måling fra optagelsen ved hjælp af indeks 2.',
      'Den hentede måling skal have værdien 0,7.',
      'Programudskriften skal indeholde: Measurement: 0.7.',
      'Programmet skal kunne køres uden fejl.'
      ],
      explanation: 'Dit mål er at hente den tredje måling fra den anden ECG optagelse.',
      teacherNotes: {
        concept: 'I en liste af lister vælger det første indeks den indre liste. Det næste indeks vælger et element i den liste. Begge indekser starter ved nul.',
        knownIssues: [
          'Det første indeks vælger allerede den anden optagelse.',
          'Det andet indeks vælger den første måling i optagelsen, selvom opgaven beder om den tredje.',
          'Eleven kan komme til at ændre begge indekser, fordi de to indeksers roller bliver blandet sammen.',
        ],
        hintLadder: [
          'Bed eleven køre koden og finde den viste værdi i en af optagelserne.',
          'Spørg, hvad ecg[1] ville give, hvis de fjernede den sidste kantede parentes med indeks.',
          'Bed eleven tælle målingerne i den valgte optagelse med Pythons nummerering.',
          'Spørg, hvilket af de to indekser der skal ændres, og hvorfor det andet kan blive stående.',
        ],
      },
    },
    {
      label: 'ECG-tidsinterval',
      starterCode: `# ECG measurements taken twice per second, starting at 0 seconds
ecg = [0.1, 0.3, 0.8, 0.4, 0.2, 0.7, 0.5, 0.3]
samples_per_second = 2

start_time = 2
end_time = 3

start_index = start_time
end_index = end_time

selected = ecg[start_index:end_index + 1]
print("Selected measurements:", selected)
`,
      exercisePrompt: 'Udskriv ECG-målingerne fra 2,0 til 3,0 sekunder, inklusive begge endepunkter.',
      verificationCriteria: [
      'Programmet skal vælge ECG-målinger fra 2,0 til 3,0 sekunder, inklusive begge endepunkter.',
      'Programmet skal omregne tid til listeindekser ved hjælp af samples_per_second.',
      'Startindekset skal svare til 2,0 sekunder, hvilket er indeks 4.',
      'Slutindekset skal inkludere målingen ved 3,0 sekunder, hvilket er indeks 6.',
      'De valgte målinger skal være [0.8, 0.4, 0.2].',
      'Programudskriften skal indeholde: Selected measurements: [0.8, 0.4, 0.2].',
      'Programmet skal kunne køres uden fejl.',
      'Forskellige korrekte implementeringer accepteres, hvis de vælger det rigtige tidsinterval.'
      ],
      explanation: 'Optagelsen starter ved 0 sekunder og indeholder to målinger pr. sekund. Vælg målingerne ved 2,0, 2,5 og 3,0 sekunder.',
      teacherNotes: {
        concept: 'Tid i sekunder omregnes til et listeindeks ved hjælp af antallet af målinger pr. sekund. En Python-slice inkluderer startindekset og stopper før slutgrænsen.',
        knownIssues: [
          'Start- og sluttid bruges direkte som listeindekser. Med to målinger pr. sekund passer de indekser til et tidligere tidsinterval.',
          'Udtrykket end_index + 1 er allerede nødvendigt for at få målingen ved sluttidspunktet med.',
          'Eleven kan rette startindekset og glemme at omregne slutindekset.',
        ],
        hintLadder: [
          'Spørg, hvor mange målinger eleven forventer mellem 2,0 og 3,0 sekunder, når begge endepunkter tæller med.',
          'Bed eleven sætte tidspunkter på de første tre målinger, når optagelsen starter ved 0 sekunder.',
          'Spørg, hvordan samples_per_second kan bruges til at finde indekset for både start- og sluttid.',
          'Bed eleven forklare, hvad der ville ske med den sidste måling, hvis de fjernede + 1 fra slicen.',
        ],
      },
    },
  ],

  'for-loops': [
    exercises['for-loops'],
    {
      label: 'EMG-akkumulering',
      starterCode: `emg = [0.2, 0.4, 0.6, 0.3, 0.5]

total = 0
for measurement in emg:
    total = measurement

average = total / len(emg)
print("Average EMG:", average)
`,
      exercisePrompt: 'Ret løkken, så alle fem EMG-målinger indgår i gennemsnittet.',
      verificationCriteria: [
      'Programmet skal beregne gennemsnittet af alle fem EMG-målinger.',
      'Programmet skal lægge målingerne sammen i stedet for at overskrive løbende total.',
      'Den løbende total skal inkludere hver måling i listen.',
      'Gennemsnittet skal beregnes ved at dividere summen med antallet af målinger.',
      'Det forventede gennemsnit skal være 0,4.',
      'Programudskriften skal indeholde: Average EMG: 0.4.',
      'Programmet skal kunne køres uden fejl.',
      'Forskellige korrekte akkumulatorimplementeringer accepteres.'
      ],
      explanation: 'Dit mål er at beregne gennemsnittet af alle fem EMG-målinger.',
      teacherNotes: {
        concept: 'En akkumulator gemmer en løbende sum. I hver iteration bruges den tidligere sum til at beregne den nye sum.',
        knownIssues: [
          'Linjen total = measurement overskriver summen i hver iteration.',
          'Efter løkken indeholder total kun den sidste måling. Divisionen bruger allerede listens længde.',
          'Eleven kan forsøge at ændre divisionen, selvom fejlen opstår, mens løkken opdaterer total.',
        ],
        hintLadder: [
          'Bed eleven køre programmet og sammenligne resultatet med det gennemsnit, de forventer.',
          'Spørg, hvad total indeholder efter den første og den anden iteration.',
          'Spørg, hvor den første måling bliver af, når den anden måling gemmes i total.',
          'Bed eleven beskrive, hvordan næste iteration både kan bruge den tidligere sum og den nye måling.',
        ],
      },
    },
    {
      label: 'EMG-gennemsnit pr. interval',
      starterCode: `intervals = [
    [0.2, 0.4, 0.6],
    [0.3, 0.5, 0.4],
    [0.6, 0.2, 0.2],
]

averages = []
total = 0

for interval in intervals:
    for measurement in interval:
        total = total + measurement

    average = total / len(interval)
    averages.append(round(average, 4))

print("Average per interval:", averages)
`,
      exercisePrompt: 'Beregn et separat gennemsnit for hvert EMG-interval.',
      verificationCriteria: [
      'Programmet skal beregne et separat gennemsnit for hvert EMG-interval.',
      'Programmet skal behandle hver måling i hvert interval.',
      'Den løbende total skal nulstilles i starten af hvert nyt interval.',
      'Summen fra ét interval må ikke føres videre til det næste.',
      'Hvert gennemsnit skal beregnes ved hjælp af antallet af målinger i det tilsvarende interval.',
      'De resulterende gennemsnit skal være [0.4, 0.4, 0.3333].',
      'Programudskriften skal indeholde: Average per interval: [0.4, 0.4, 0.3333].',
      'Programmet skal kunne køres uden fejl.',
      'Forskellige korrekte implementeringer med indlejrede løkker accepteres.'
      ],
      explanation: 'Dit mål er at udskrive et gennemsnit per interval ved kun at bruge målingerne i det pågældende interval.',
      teacherNotes: {
        concept: 'Den ydre løkke vælger et interval, og den indre løkke gennemgår målingerne i intervallet. Summen skal begynde ved nul for hvert nyt interval.',
        knownIssues: [
          'Total sættes til nul én gang før den ydre løkke, så summen fra det første interval følger med ind i det næste.',
          'Det første gennemsnit kan være korrekt, selvom de næste gennemsnit bliver for høje.',
          'Hvis eleven nulstiller total i den indre løkke, mister de summen ved hver ny måling.',
        ],
        hintLadder: [
          'Bed eleven sammenligne de to første gennemsnit med det, de får ved at beregne hvert interval for sig.',
          'Spørg, hvilken løkke der skifter interval, og hvilken der skifter måling.',
          'Bed eleven følge værdien af total lige før løkken starter på det andet interval.',
          'Spørg, hvor total kan nulstilles præcis én gang pr. interval.',
        ],
      },
    },
  ],

  'conditional-statements': [
    exercises['conditional-statements'],
    {
      label: 'Høje EMG-målinger',
      starterCode: `emg = [0.2, 0.5, 0.8, 0.6, 0.9]
threshold = 0.7

for measurement in emg:
    if measurement < threshold:
        print("High muscle activity:", measurement)
`,
      exercisePrompt: 'Udskriv kun de EMG-målinger, der ligger strengt over grænsen.',
      verificationCriteria: [
      'Programmet skal gennemløbe alle målinger i EMG-listen.',
      'Programmet skal sammenligne hver måling med grænsen.',
      'Programmet skal kun udskrive målinger, der er strengt større end 0,7.',
      'Programmet skal identificere 0,8 og 0,9 som høj muskelaktivitet.',
      'Programmet må ikke udskrive målinger, der er lig med eller under grænsen.',
      'Programmet skal kunne køres uden fejl.',
      'Forskellige korrekte løkke- og betingelsesimplementeringer accepteres.'
      ],
      explanation: 'Dit mål er at udskrive hver EMG-måling over grænsen. En måling lig med grænsen skal være udeladt.',
      teacherNotes: {
        concept: 'Løkken gennemgår alle målinger. If-betingelsen afgør for hver måling, om den skal udskrives.',
        knownIssues: [
          'Sammenligningen vælger målinger under grænsen, selvom opgaven beder om målinger over den.',
          'En sammenligning, der også accepterer lighed, ville give det samme output med den viste liste, fordi ingen måling er præcis lig med grænsen.',
          'Løkken gennemgår allerede hele listen. Det er betingelsen, der skal rettes.',
        ],
        hintLadder: [
          'Bed eleven forudsige, hvilke målinger der bør vises, og derefter køre programmet.',
          'Spørg, hvad if-betingelsen betyder med ord.',
          'Bed eleven følge én måling under grænsen og én over grænsen gennem betingelsen.',
          'Spørg, hvad der skal ske med en måling på præcis 0,7, hvis den tilføjes til listen.',
        ],
      },
    },
    {
      label: 'EMG-aktivitetsområder',
      starterCode: `emg = [0.1, 0.2, 0.4, 0.5, 0.8, 0.9]

lower_threshold = 0.3
upper_threshold = 0.7

for measurement in emg:
    if measurement < lower_threshold:
        print("Low activity")
    elif measurement <= lower_threshold:
        print("Normal activity")
    else:
        print("High activity")
`,
      exercisePrompt: 'Udskriv "Lav aktivitet" under 0,3, "Normal aktivitet" fra 0,3 til 0,7 og "Høj aktivitet" over 0,7.',
      verificationCriteria: [
      'Programmet skal klassificere hver EMG-måling i det korrekte aktivitetsområde.',
      'Målinger under 0,3 skal klassificeres som Low activity.',
      'Målinger fra 0,3 til 0,7, inklusive begge endepunkter, skal klassificeres som Normal activity.',
      'Målinger over 0,7 skal klassificeres som High activity.',
      'Programmet skal bruge betinget logik, der korrekt adskiller de tre områder.',
      'Programmet skal kunne køres uden fejl.',
      'Forskellige korrekte betingede implementeringer accepteres.'
      ],
      explanation: 'Klassificér hver måling som lav, normal eller høj. Begge grænseværdier tæller som normale.',
      teacherNotes: {
        concept: 'Python afprøver if og elif i rækkefølge og vælger den første sande gren. Når elif nås, ved vi allerede, at målingen ikke er under den nedre grænse.',
        knownIssues: [
          'Elif sammenligner med den nedre grænse igen, så de viste værdier i normalområdet ender i else-grenen.',
          'Den øvre grænse er defineret, men bruges ikke i betingelsen.',
          'En løsning med en streng øvre grænse ville klassificere 0,7 som høj, selvom opgaven siger, at den tæller som normal.',
        ],
        hintLadder: [
          'Bed eleven vælge en måling midt i normalområdet og forudsige dens kategori.',
          'Bed eleven følge målingen gennem if og elif og fortælle, hvor den ender.',
          'Spørg, hvad vi allerede ved om målingen, når den første betingelse er falsk.',
          'Spørg, hvilken grænse elif stadig skal tjekke, og hvordan præcis 0,3 og 0,7 bør klassificeres.',
        ],
      },
    },
  ],
}
