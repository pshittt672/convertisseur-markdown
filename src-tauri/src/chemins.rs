//! Validation des chemins reçus de la fenêtre et liste des documents à convertir.
//!
//! Toute commande qui touche un fichier passe par ces fonctions : extension vérifiée,
//! liens symboliques refusés, fichiers temporaires d'Office ignorés, nombre d'entrées plafonné.

use serde::Serialize;
use std::path::{Path, PathBuf};

pub const EXTENSIONS_DOCUMENTS: [&str; 3] = ["pdf", "docx", "xlsx"];
pub const MAX_ENTREES: usize = 10_000;

/// Un document de la liste, tel que la fenêtre l'affiche.
#[derive(Debug, Clone, Serialize, PartialEq)]
pub struct Entree {
    pub chemin: String,
    pub nom: String,
    pub dossier: String,
    pub md_existe: bool,
}

fn extension_minuscule(p: &Path) -> Option<String> {
    p.extension().and_then(|e| e.to_str()).map(|e| e.to_lowercase())
}

fn est_lien(p: &Path) -> bool {
    std::fs::symlink_metadata(p).map(|m| m.file_type().is_symlink()).unwrap_or(false)
}

fn est_temporaire_office(p: &Path) -> bool {
    p.file_name().and_then(|n| n.to_str()).is_some_and(|n| n.starts_with("~$"))
}

fn valider_fichier(p: &Path, extensions: &[&str], formats: &str) -> Result<PathBuf, String> {
    if !p.is_absolute() {
        return Err(format!("Chemin relatif refusé : {}", p.display()));
    }
    if est_lien(p) {
        return Err(format!("Les raccourcis (liens symboliques) ne sont pas acceptés : {}", p.display()));
    }
    if !p.is_file() {
        return Err(format!("Fichier introuvable : {}", p.display()));
    }
    match extension_minuscule(p) {
        Some(e) if extensions.contains(&e.as_str()) => Ok(p.to_path_buf()),
        _ => Err(format!("Format non pris en charge (attendu : {formats}) : {}", p.display())),
    }
}

/// Document existant, d'extension .pdf/.docx/.xlsx, qui n'est pas un lien symbolique.
pub fn valider_document(p: &Path) -> Result<PathBuf, String> {
    valider_fichier(p, &EXTENSIONS_DOCUMENTS, ".pdf, .docx ou .xlsx")
}

/// Fichier .md existant, qui n'est pas un lien symbolique.
pub fn valider_md(p: &Path) -> Result<PathBuf, String> {
    valider_fichier(p, &["md"], ".md")
}

/// Document d'origine d'un .md (même nom, à côté) : .pdf, puis .docx, puis .xlsx.
pub fn source_de(md: &Path) -> Option<PathBuf> {
    EXTENSIONS_DOCUMENTS
        .iter()
        .map(|ext| md.with_extension(ext))
        .find(|p| p.is_file() && !est_lien(p))
}

fn est_document(p: &Path) -> bool {
    !est_temporaire_office(p)
        && extension_minuscule(p).is_some_and(|e| EXTENSIONS_DOCUMENTS.contains(&e.as_str()))
}

fn entree(p: &Path) -> Entree {
    Entree {
        chemin: p.to_string_lossy().into_owned(),
        nom: p.file_name().map(|n| n.to_string_lossy().into_owned()).unwrap_or_default(),
        dossier: p.parent().map(|d| d.to_string_lossy().into_owned()).unwrap_or_default(),
        md_existe: p.with_extension("md").is_file(),
    }
}

/// Développe fichiers et dossiers (sous-dossiers si `recursif`) en entrées triées, sans doublon.
pub fn lister(chemins: &[PathBuf], recursif: bool, max: usize) -> Result<Vec<Entree>, String> {
    let trop = || format!("Plus de {max} documents : choisissez un dossier plus petit.");
    let mut vus = std::collections::HashSet::new();
    let mut trouves: Vec<PathBuf> = Vec::new();
    let mut ajouter = |p: PathBuf, trouves: &mut Vec<PathBuf>| -> Result<(), String> {
        if vus.insert(p.to_string_lossy().to_lowercase()) {
            if trouves.len() >= max {
                return Err(trop());
            }
            trouves.push(p);
        }
        Ok(())
    };
    for depart in chemins {
        if est_lien(depart) {
            continue;
        }
        if depart.is_file() {
            if est_document(depart) {
                ajouter(depart.clone(), &mut trouves)?;
            }
            continue;
        }
        let mut a_voir = vec![depart.clone()];
        while let Some(dossier) = a_voir.pop() {
            let Ok(contenu) = std::fs::read_dir(&dossier) else { continue };
            for element in contenu.flatten() {
                let p = element.path();
                if est_lien(&p) {
                    continue;
                }
                if p.is_dir() {
                    if recursif {
                        a_voir.push(p);
                    }
                } else if est_document(&p) {
                    ajouter(p, &mut trouves)?;
                }
            }
        }
    }
    let mut entrees: Vec<Entree> = trouves.iter().map(|p| entree(p)).collect();
    entrees.sort_by_key(|e| (e.dossier.to_lowercase(), e.nom.to_lowercase()));
    Ok(entrees)
}

#[cfg(test)]
pub(crate) mod tests {
    use super::*;
    use std::fs;

    /// Dossier temporaire supprimé à la fin du test.
    pub struct DossierTest(pub PathBuf);
    impl DossierTest {
        pub fn nouveau(nom: &str) -> Self {
            let horodatage = std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .unwrap()
                .as_nanos();
            let p = std::env::temp_dir().join(format!("convmd-{nom}-{}-{horodatage}", std::process::id()));
            fs::create_dir_all(&p).unwrap();
            DossierTest(p)
        }
        pub fn fichier(&self, rel: &str) -> PathBuf {
            let p = self.0.join(rel);
            fs::create_dir_all(p.parent().unwrap()).unwrap();
            fs::write(&p, b"contenu fictif").unwrap();
            p
        }
    }
    impl Drop for DossierTest {
        fn drop(&mut self) {
            let _ = fs::remove_dir_all(&self.0);
        }
    }

    #[test]
    fn refuse_extension_inconnue() {
        let d = DossierTest::nouveau("ext");
        let exe = d.fichier("programme.exe");
        assert!(valider_document(&exe).is_err());
        let pdf = d.fichier("Cours.PDF");
        assert!(valider_document(&pdf).is_ok());
        assert!(valider_md(&pdf).is_err());
    }

    #[test]
    fn refuse_chemin_relatif() {
        assert!(valider_document(Path::new("--forcer.pdf")).is_err());
        assert!(valider_md(Path::new(r"dossier.md")).is_err());
    }

    #[test]
    fn refuse_fichier_absent() {
        let d = DossierTest::nouveau("absent");
        assert!(valider_document(&d.0.join("absent.pdf")).is_err());
    }

    #[test]
    fn refuse_lien_symbolique() {
        let d = DossierTest::nouveau("lien");
        let vrai = d.fichier("vrai.pdf");
        let lien = d.0.join("lien.pdf");
        #[cfg(windows)]
        let cree = std::os::windows::fs::symlink_file(&vrai, &lien).is_ok();
        #[cfg(not(windows))]
        let cree = std::os::unix::fs::symlink(&vrai, &lien).is_ok();
        if !cree {
            eprintln!("lien symbolique non créé (droits Windows) : test ignoré");
            return;
        }
        assert!(valider_document(&lien).is_err());
        let liste = lister(&[d.0.clone()], false, MAX_ENTREES).unwrap();
        assert_eq!(liste.len(), 1, "le lien ne doit pas être listé");
    }

    #[test]
    fn accepte_accents_et_apostrophe() {
        let d = DossierTest::nouveau("accents");
        let p = d.fichier("é è ’/Cours d’été – Café.pdf");
        assert!(valider_document(&p).is_ok());
        let liste = lister(&[p.clone()], false, MAX_ENTREES).unwrap();
        assert_eq!(liste[0].nom, "Cours d’été – Café.pdf");
    }

    #[test]
    fn ignore_fichiers_temporaires_office() {
        let d = DossierTest::nouveau("tmp");
        d.fichier("~$rapport.docx");
        d.fichier("rapport.docx");
        d.fichier("notes.txt");
        let liste = lister(&[d.0.clone()], false, MAX_ENTREES).unwrap();
        let noms: Vec<_> = liste.iter().map(|e| e.nom.as_str()).collect();
        assert_eq!(noms, vec!["rapport.docx"]);
    }

    #[test]
    fn recursif_et_md_existe() {
        let d = DossierTest::nouveau("rec");
        d.fichier("a.pdf");
        d.fichier("a.md");
        d.fichier("sous/b.xlsx");
        let plat = lister(&[d.0.clone()], false, MAX_ENTREES).unwrap();
        assert_eq!(plat.len(), 1);
        assert!(plat[0].md_existe);
        let tout = lister(&[d.0.clone()], true, MAX_ENTREES).unwrap();
        assert_eq!(tout.len(), 2);
        assert!(!tout.iter().find(|e| e.nom == "b.xlsx").unwrap().md_existe);
    }

    #[test]
    fn sans_doublon() {
        let d = DossierTest::nouveau("doublon");
        let p = d.fichier("a.pdf");
        let liste = lister(&[p.clone(), d.0.clone(), p], false, MAX_ENTREES).unwrap();
        assert_eq!(liste.len(), 1);
    }

    #[test]
    fn retrouve_le_document_d_origine() {
        let d = DossierTest::nouveau("source");
        let md = d.fichier("cours.md");
        assert_eq!(source_de(&md), None);
        let docx = d.fichier("cours.docx");
        assert_eq!(source_de(&md), Some(docx));
        let pdf = d.fichier("cours.pdf");
        assert_eq!(source_de(&md), Some(pdf), "le PDF passe en premier, comme dans le moteur");
    }

    #[test]
    fn limite_10000_entrees() {
        let d = DossierTest::nouveau("limite");
        for i in 0..6 {
            d.fichier(&format!("doc{i}.pdf"));
        }
        assert_eq!(lister(&[d.0.clone()], false, 6).unwrap().len(), 6);
        let err = lister(&[d.0.clone()], false, 5).unwrap_err();
        assert!(err.contains("5"), "{err}");
    }
}
