"""Einstellungen von Fontify. Kellerwolke, Leitstelle und weitere Konten bringt das Gerüst mit; die Seite Einstellungen
der Oberfläche entsteht daraus von selbst."""

from pydantic import Field

from appkern.app import Grundeinstellungen
from appkern.app.einstellungen import Anmeldeart, anmeldung_feld

SCHRIFTEN = {"gruppe": "Sammlung", "bereich": "Schriften"}


class AppEinstellungen(Grundeinstellungen):
    # ohne Kellerwolke nutzbar; wer eine hat, stellt auf die Anmeldung mit dem Konto um
    anmeldung: Anmeldeart = anmeldung_feld("ohne")
    sammlung_ordner: str = Field("", title="Ordner der Sammlung", json_schema_extra=SCHRIFTEN,
                                 description="Ordner mit der Schriftensammlung, etwa ein Klon auf dem Netzlaufwerk. Fontify "
                                             "liest ihn nur und verändert dort nichts.")
    sammlung_quelle: str = Field("https://github.com/google/fonts.git", title="Quelle der Sammlung", pattern=r"^https://\S+$",
                                 json_schema_extra=SCHRIFTEN,
                                 description="Git-Adresse, von der \"Sammlung holen\" lädt. Nur nötig, wenn oben kein Ordner steht.")
    nutzung_abrufen: bool = Field(True, title="Beliebtheit und Verbreitung abrufen", json_schema_extra=SCHRIFTEN,
                                  description="Holt beim ersten Start öffentliche Listen, wie oft Schriften geladen und "
                                              "gewählt werden. Fontify überträgt dabei nichts über dich oder deine Auswahl.")
    zwischenspeicher_mb: int = Field(2000, ge=100, le=100_000, title="Zwischenspeicher",
                                     json_schema_extra={**SCHRIFTEN, "einheit": "MB", "schritt": 100},
                                     description="So viel Platz belegen fertige Web-Schriften und Vorschauen höchstens, ebenso "
                                                 "die in der Werkstatt benutzten Schriften der Sammlung. Wird "
                                                 "es mehr, gehen die am längsten nicht genutzten zuerst; sie entstehen bei "
                                                 "Bedarf neu.")
