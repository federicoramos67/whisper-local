"""Idiomas que entiende Whisper, con su nombre en español."""

PRINCIPALES = [("es", "Español"), ("en", "Inglés"), ("pt", "Portugués")]

_RESTO = """af Afrikáans|sq Albanés|de Alemán|am Amárico|ar Árabe|hy Armenio|as Asamés|az Azerí|ba Baskir|bn Bengalí
be Bielorruso|my Birmano|bs Bosnio|br Bretón|bg Búlgaro|kn Canarés|yue Cantonés|ca Catalán|cs Checo|zh Chino
si Cingalés|ko Coreano|ht Criollo haitiano|hr Croata|da Danés|sk Eslovaco|sl Esloveno|et Estonio|eu Euskera
fo Feroés|fi Finés|fr Francés|gl Gallego|cy Galés|ka Georgiano|el Griego|gu Guyaratí|ha Hausa|haw Hawaiano
he Hebreo|hi Hindi|hu Húngaro|id Indonesio|is Islandés|it Italiano|ja Japonés|jw Javanés|km Jemer|kk Kazajo
lo Lao|la Latín|lv Letón|ln Lingala|lt Lituano|lb Luxemburgués|mk Macedonio|ml Malabar|ms Malayo|mg Malgache
mt Maltés|mi Maorí|mr Maratí|mn Mongol|nl Neerlandés|ne Nepalí|no Noruego|nn Noruego nynorsk|oc Occitano
pa Panyabí|ps Pastún|fa Persa|pl Polaco|ro Rumano|ru Ruso|sa Sánscrito|sr Serbio|sn Shona|sd Sindhi|so Somalí
sw Suajili|sv Sueco|su Sundanés|tl Tagalo|th Tailandés|ta Tamil|tt Tártaro|tg Tayiko|te Telugu|bo Tibetano
tr Turco|tk Turcomano|uk Ucraniano|ur Urdu|uz Uzbeko|vi Vietnamita|yi Yidis|yo Yoruba"""

RESTO = [tuple(par.split(" ", 1)) for linea in _RESTO.split("\n") for par in linea.split("|")]
NOMBRES = dict(PRINCIPALES + RESTO)
