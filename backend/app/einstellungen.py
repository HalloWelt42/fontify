"""Einstellungen von Fontify. Kellerwolke, Leitstelle und weitere Konten bringt das Gerüst mit; die Seite Einstellungen
der Oberfläche entsteht daraus von selbst."""

from typing import Literal

from pydantic import Field

from appkern.app import Grundeinstellungen
from appkern.app.einstellungen import Anmeldeart, anmeldung_feld

SCHRIFTEN = {"gruppe": "Sammlung", "bereich": "Schriften"}
SEMANTIK = {"gruppe": "Semantische Suche", "bereich": "Schriften"}
Takt = Literal["aus", "taeglich", "woechentlich", "monatlich"]


class AppEinstellungen(Grundeinstellungen):
    # ohne Kellerwolke nutzbar; wer eine hat, stellt auf die Anmeldung mit dem Konto um
    anmeldung: Anmeldeart = anmeldung_feld("ohne")
    sammlung_ordner: str = Field("", title="Ordner der Sammlung", json_schema_extra=SCHRIFTEN,
                                 description="Ordner mit der Schriftensammlung, etwa ein Klon auf dem Netzlaufwerk. Fontify "
                                             "schreibt nur hinein, wenn du ein Update übernimmst.")
    sammlung_quelle: str = Field("https://github.com/google/fonts.git", title="Quelle der Sammlung", pattern=r"^https://\S+$",
                                 json_schema_extra=SCHRIFTEN,
                                 description="Git-Adresse, von der \"Sammlung holen\" lädt und bei der Fontify nach Updates sieht.")
    updates_nachsehen: Takt = Field("woechentlich", title="Nach Updates sehen",
                                    json_schema_extra={**SCHRIFTEN, "beschriftungen": {
                                        "aus": "Nur auf Knopfdruck", "taeglich": "Täglich", "woechentlich": "Wöchentlich", "monatlich": "Monatlich"}},
                                    description="Sieht bei der Quelle der Sammlung und beim Symbolpaket nach Neuem und meldet es am "
                                                "Zahnrad. Übernommen wird nur, was du auf der Seite Updates bestätigst.")
    nutzung_abrufen: bool = Field(True, title="Beliebtheit und Verbreitung abrufen", json_schema_extra=SCHRIFTEN,
                                  description="Holt beim ersten Start öffentliche Listen, wie oft Schriften geladen und "
                                              "gewählt werden. Fontify überträgt dabei nichts über dich oder deine Auswahl.")
    zwischenspeicher_mb: int = Field(2000, ge=100, le=100_000, title="Zwischenspeicher",
                                     json_schema_extra={**SCHRIFTEN, "einheit": "MB", "schritt": 100},
                                     description="So viel Platz belegen fertige Web-Schriften und Vorschauen höchstens, ebenso "
                                                 "die in der Werkstatt benutzten Schriften der Sammlung. Wird "
                                                 "es mehr, gehen die am längsten nicht genutzten zuerst; sie entstehen bei "
                                                 "Bedarf neu.")
    semantik: bool = Field(True, title="Semantische Suche und Übersetzung", json_schema_extra=SEMANTIK,
                           description="Findet auch, was dem Sinn nach passt, versteht freie Sätze und übersetzt Beschreibungen. "
                                       "Alle Modelle rechnen über die Leitstelle; ohne sie sucht Fontify nach Wörtern.")
    modell_embeddings: str = Field("text-embedding-bge-m3", title="Modell für Embeddings", min_length=1, json_schema_extra=SEMANTIK,
                                   description="Ein anderes Modell rechnet alle Embeddings neu.")
    modell_text: str = Field("qwen/qwen3-next-80b", title="Sprachmodell", min_length=1, json_schema_extra=SEMANTIK,
                             description="Deutet freie Sätze in der Suche und übersetzt Beschreibungen.")
