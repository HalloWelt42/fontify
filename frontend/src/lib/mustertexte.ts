// Platzhalter der Musterseiten. Eigene Texte ersetzen sie Stelle für Stelle und bleiben in diesem Browser gemerkt.
export const MUSTERTEXTE = {
  titel: "Herbstfest im Garten",
  absatz1: "Am Morgen lag der Nebel noch über den Wiesen, und vom Hof her roch es nach Äpfeln. Die ersten Gäste kamen zu Fuß, mit Körben und Decken unter dem Arm.",
  absatz2: "Bis zum Mittag standen lange Tische unter den Bäumen. Wer wollte, half beim Pressen, die anderen setzten sich in die Sonne und warteten auf den ersten Saft.",
  absatz3: "Gegen Abend wurden Lichter in die Zweige gehängt. Jemand holte ein Akkordeon, und auf dem Kies wurde getanzt, bis es kühl wurde.",
  notiz: "Nächstes Jahr wieder!",
  einladung: "Du bist eingeladen",
  unterzeile: "Ein Tag zwischen Äpfeln und Akkordeon",
  vorspann: "Saft pressen, Kuchen essen, bis zum Abend bleiben.",
  taste: "Zum Programm",
  marke: "Obsthof",
  wort1: "Saft", wort2: "Kuchen", wort3: "Musik",
  satz1: "Bis zum Mittag standen lange Tische unter den Bäumen.",
  satz2: "Die ersten Gäste kamen zu Fuß, mit Körben und Decken.",
  satz3: "Gegen Abend wurden Lichter in die Zweige gehängt.",
  termin: "Samstag, 4. Oktober, 14 Uhr",
  ort: "Obsthof am Mühlbach",
};
export const SEITEN = [["buch", "Buchseite", "fa-book-open"], ["web", "Webseite", "fa-window-maximize"], ["plakat", "Plakat", "fa-image"], ["artikel", "Artikel", "fa-newspaper"], ["karte", "Karte", "fa-envelope-open-text"]] as const;
export type Seite = (typeof SEITEN)[number][0];
