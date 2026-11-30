//! Réglages du poste (règle R4) : case « Sous-dossiers », dernier dossier ouvert, taille du texte.
//! Aucun document ni aucune donnée de personne n'y est conservé.

use serde::{Deserialize, Serialize};
use std::path::Path;

pub const TAILLE_MIN: u8 = 11;
pub const TAILLE_MAX: u8 = 18;
pub const TAILLE_DEFAUT: u8 = 13;

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(default)]
pub struct Reglages {
    pub sous_dossiers: bool,
    pub dernier_dossier: Option<String>,
    pub taille_texte: u8,
}

impl Default for Reglages {
    fn default() -> Self {
        Reglages { sous_dossiers: true, dernier_dossier: None, taille_texte: TAILLE_DEFAUT }
    }
}

/// Lit les réglages ; valeurs par défaut si le fichier est absent ou illisible ; taille bornée.
pub fn lire(chemin: &Path) -> Reglages {
    let mut r: Reglages = std::fs::read_to_string(chemin)
        .ok()
        .and_then(|t| serde_json::from_str(&t).ok())
        .unwrap_or_default();
    r.taille_texte = r.taille_texte.clamp(TAILLE_MIN, TAILLE_MAX);
    r
}

/// Écrit les réglages de façon atomique (fichier temporaire puis remplacement).
pub fn ecrire(chemin: &Path, r: &Reglages) -> Result<(), String> {
    if let Some(dossier) = chemin.parent() {
        std::fs::create_dir_all(dossier).map_err(|e| format!("Dossier des réglages : {e}"))?;
    }
    let mut propre = r.clone();
    propre.taille_texte = propre.taille_texte.clamp(TAILLE_MIN, TAILLE_MAX);
    let texte = serde_json::to_string_pretty(&propre).map_err(|e| e.to_string())?;
    let tmp = chemin.with_extension("json.tmp");
    std::fs::write(&tmp, texte).map_err(|e| format!("Écriture des réglages : {e}"))?;
    std::fs::rename(&tmp, chemin).map_err(|e| {
        let _ = std::fs::remove_file(&tmp);
        format!("Écriture des réglages : {e}")
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::chemins::tests::DossierTest;

    #[test]
    fn reglages_par_defaut_si_absent() {
        let d = DossierTest::nouveau("reg-absent");
        assert_eq!(lire(&d.0.join("reglages.json")), Reglages::default());
    }

    #[test]
    fn reglages_corrompus_ignores() {
        let d = DossierTest::nouveau("reg-corrompu");
        let p = d.0.join("reglages.json");
        std::fs::write(&p, b"{ pas du json").unwrap();
        assert_eq!(lire(&p), Reglages::default());
    }

    #[test]
    fn taille_texte_bornee() {
        let d = DossierTest::nouveau("reg-taille");
        let p = d.0.join("reglages.json");
        std::fs::write(&p, br#"{"taille_texte": 40}"#).unwrap();
        assert_eq!(lire(&p).taille_texte, TAILLE_MAX);
        std::fs::write(&p, br#"{"taille_texte": 2}"#).unwrap();
        assert_eq!(lire(&p).taille_texte, TAILLE_MIN);
    }

    #[test]
    fn aller_retour() {
        let d = DossierTest::nouveau("reg-aller");
        let p = d.0.join("sous").join("reglages.json");
        let r = Reglages { sous_dossiers: false, dernier_dossier: Some(r"C:\Cours d’été".into()), taille_texte: 15 };
        ecrire(&p, &r).unwrap();
        assert_eq!(lire(&p), r);
        assert!(!p.with_extension("json.tmp").exists());
    }
}
