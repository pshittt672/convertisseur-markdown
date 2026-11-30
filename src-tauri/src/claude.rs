//! Relecture facultative par Claude Code (dérogation D2, sur choix de l'utilisateur).
//!
//! Le logiciel ne fait que détecter `claude.exe` et le lancer avec une consigne et des outils limités,
//! dans le dossier des fichiers à relire. Il n'installe rien et n'exécute aucun script téléchargé.

use std::collections::BTreeMap;
use std::path::{Path, PathBuf};
use std::process::Command;

/// Page officielle d'installation (vérifiée le 30/11/2026).
pub const AIDE_INSTALLATION: &str = "https://code.claude.com/docs/en/setup";

#[derive(Debug, Clone, serde::Serialize, PartialEq)]
pub struct EtatClaude {
    pub present: bool,
    pub version: Option<String>,
    pub git_present: bool,
}

/// Cherche `claude.exe` dans le PATH puis dans `%USERPROFILE%\.local\bin` (installateur officiel).
/// Seul un exécutable `.exe` est accepté : un `.cmd` exigerait de passer par un shell.
fn dans_path(path: Option<&std::ffi::OsStr>, nom: &str) -> Option<PathBuf> {
    std::env::split_paths(path?).map(|d| d.join(nom)).find(|p| p.is_file())
}

pub fn trouver_claude(path: Option<&std::ffi::OsStr>, profil: Option<&Path>) -> Option<PathBuf> {
    dans_path(path, "claude.exe").or_else(|| {
        profil.map(|p| p.join(".local").join("bin").join("claude.exe")).filter(|p| p.is_file())
    })
}

/// Indique si `git.exe` est dans le PATH (Git pour Windows, facultatif pour Claude Code).
pub fn git_present(path: Option<&std::ffi::OsStr>) -> bool {
    dans_path(path, "git.exe").is_some()
}

/// Regroupe les fichiers par dossier (une relecture par dossier), ordre stable.
pub fn grouper_par_dossier(mds: &[PathBuf]) -> Vec<(PathBuf, Vec<PathBuf>)> {
    let mut groupes: BTreeMap<PathBuf, Vec<PathBuf>> = BTreeMap::new();
    for md in mds {
        let dossier = md.parent().map(Path::to_path_buf).unwrap_or_default();
        groupes.entry(dossier).or_default().push(md.clone());
    }
    groupes.into_iter().collect()
}

/// Fichier .md à relire et son original préparé par le moteur (texte et images des pages).
#[derive(Debug, Clone, PartialEq)]
pub struct Reference {
    pub md: PathBuf,
    pub texte: Option<PathBuf>,
    pub images: Vec<PathBuf>,
}

/// Consigne passée en argument : courte, la consigne complète est dans CONSIGNE.md (taille de commande bornée).
pub const CONSIGNE_COURTE: &str = "Lis le fichier CONSIGNE.md de ce dossier et suis exactement ses instructions.";

/// Contenu de CONSIGNE.md : liste des copies de travail et de leur original préparé, puis les instructions.
pub fn consigne_fichier(references: &[Reference]) -> String {
    let mut liste = String::new();
    for r in references {
        liste.push_str(&format!("- {}\n", r.md.display()));
        match &r.texte {
            Some(t) => {
                liste.push_str(&format!("  texte de l'original, page par page : {}\n", t.display()));
                if !r.images.is_empty() {
                    let images: Vec<String> = r.images.iter().map(|i| i.display().to_string()).collect();
                    liste.push_str(&format!("  images des premières pages : {}\n", images.join(", ")));
                }
            }
            None => liste.push_str("  (original indisponible : relis le .md seul et signale-le)\n"),
        }
    }
    format!(
        "# Consigne de relecture\n\n\
Les fichiers Markdown suivants ont été produits automatiquement à partir d'un document PDF, Word ou Excel. \
Pour chacun, l'original a été préparé à ton intention (texte et, pour un PDF, images des pages) :\n\n{liste}\n\
Pour chaque fichier :\n\
1. Compare-le à son original en lisant ces fichiers avec l'outil Read (les images montrent la mise en page). \
Ne lance aucune commande.\n\
2. Corrige la mise en forme : titres Markdown, tableaux mal reconstruits, listes, paragraphes ou phrases \
coupés, ordre de lecture. Signale en italique les images qui portent du texte utile.\n\
3. Corrige les fautes de frappe évidentes, sauf dans les citations d'auteurs.\n\
4. N'invente ni ne supprime aucun contenu. Ne modifie que ces fichiers .md, et ne touche à aucun autre fichier.\n\n\
Termine par un compte rendu bref en français, fichier par fichier, avec les corrections faites et ce que \
tu n'as pas pu restituer.\n"
    )
}

/// Nom unique de la copie de travail d'un .md (numéro + nom d'origine).
pub fn nom_travail(numero: usize, md: &Path) -> String {
    let nom = md.file_name().map(|n| n.to_string_lossy().into_owned()).unwrap_or_else(|| "fichier.md".into());
    format!("{numero:03}-{nom}")
}

/// Recopie la copie de travail à la place du .md d'origine si elle a changé (écriture atomique).
/// Renvoie true si le fichier d'origine a été remplacé.
pub fn recopier_si_modifie(travail: &Path, cible: &Path, contenu_a_la_copie: &[u8]) -> Result<bool, String> {
    let nouveau = std::fs::read(travail).map_err(|e| format!("Lecture de la copie relue : {e}"))?;
    let actuel = std::fs::read(cible).map_err(|e| format!("Lecture de {} : {e}", cible.display()))?;
    if actuel != contenu_a_la_copie {
        return Err(format!("{} a été modifié pendant la relecture : la version relue n'a pas été recopiée", cible.display()));
    }
    if actuel == nouveau {
        return Ok(false);
    }
    // suffixe propre au logiciel (le même que le moteur) : un « .tmp » de l'utilisateur n'est jamais touché,
    // et un reste de recopie arrêtée brutalement est écrasé puis remplacé ici
    let tmp = PathBuf::from(format!("{}.convertisseur-tmp", cible.display()));
    std::fs::write(&tmp, &nouveau).map_err(|e| format!("Écriture de {} : {e}", cible.display()))?;
    std::fs::rename(&tmp, cible).map_err(|e| {
        let _ = std::fs::remove_file(&tmp);
        format!("Remplacement de {} : {e}", cible.display())
    })?;
    Ok(true)
}

/// `claude -p <consigne courte> --restricted --strict-mcp-config --tools Read,Edit,Write,Glob,Grep
/// --permission-mode acceptEdits --output-format stream-json --verbose`, dans le dossier de travail :
/// aucun outil d'exécution, réglages et extensions de l'utilisateur ignorés, fichiers confinés au dossier.
pub fn commande_relire(claude: &Path, travail: &Path) -> Command {
    let mut c = Command::new(claude);
    // --no-session-persistence : Claude Code ne garde pas l'historique de la relecture sur le disque
    c.args(["-p", CONSIGNE_COURTE, "--restricted", "--strict-mcp-config", "--no-session-persistence"])
        .args(["--tools", "Read,Edit,Write,Glob,Grep", "--permission-mode", "acceptEdits"])
        .args(["--output-format", "stream-json", "--verbose"])
        .current_dir(travail);
    crate::moteur::sans_console(&mut c);
    c
}

/// État de Claude Code sur ce poste (présence, version, Git).
pub fn etat() -> EtatClaude {
    let path = std::env::var_os("PATH");
    let profil = std::env::var_os("USERPROFILE").map(PathBuf::from);
    let claude = trouver_claude(path.as_deref(), profil.as_deref());
    let version = claude.as_ref().and_then(|c| {
        let mut cmd = Command::new(c);
        cmd.arg("--version").stdin(std::process::Stdio::null());
        crate::moteur::sans_console(&mut cmd);
        cmd.output().ok().filter(|s| s.status.success())
            .map(|s| String::from_utf8_lossy(&s.stdout).trim().to_string())
    });
    EtatClaude { present: claude.is_some(), version, git_present: git_present(path.as_deref()) }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::chemins::tests::DossierTest;

    fn args(c: &Command) -> Vec<String> {
        c.get_args().map(|a| a.to_string_lossy().into_owned()).collect()
    }

    #[test]
    fn trouve_claude_exe_et_ignore_cmd() {
        let d = DossierTest::nouveau("claude");
        let avec_cmd = d.0.join("npm");
        std::fs::create_dir_all(&avec_cmd).unwrap();
        std::fs::write(avec_cmd.join("claude.cmd"), b"@echo off").unwrap();
        let path = std::ffi::OsString::from(avec_cmd.as_os_str());
        assert_eq!(trouver_claude(Some(&path), None), None);
        let exe = d.fichier(r".local\bin\claude.exe");
        assert_eq!(trouver_claude(Some(&path), Some(&d.0)), Some(exe));
    }

    #[test]
    fn detecte_git() {
        let d = DossierTest::nouveau("git");
        let bin = d.fichier(r"Git\cmd\git.exe").parent().unwrap().to_path_buf();
        assert!(git_present(Some(bin.as_os_str())));
        assert!(!git_present(Some(d.0.as_os_str())));
    }

    #[test]
    fn groupe_par_dossier() {
        let f = vec![PathBuf::from(r"C:\B\x.md"), PathBuf::from(r"C:\A\y.md"), PathBuf::from(r"C:\B\z.md")];
        let g = grouper_par_dossier(&f);
        assert_eq!(g.len(), 2);
        assert_eq!(g[0].0, PathBuf::from(r"C:\A"));
        assert_eq!(g[1].1, vec![PathBuf::from(r"C:\B\x.md"), PathBuf::from(r"C:\B\z.md")]);
    }

    fn reference(md: &str, texte: Option<&str>, images: &[&str]) -> Reference {
        Reference { md: PathBuf::from(md), texte: texte.map(PathBuf::from), images: images.iter().map(PathBuf::from).collect() }
    }

    #[test]
    fn consigne_dans_un_fichier() {
        let refs = vec![
            reference(r"C:\T\travail\001-a.md", Some(r"C:\T\original\001-a\texte.txt"), &[r"C:\T\original\001-a\page-001.png"]),
            reference(r"C:\T\travail\002-b.md", None, &[]),
        ];
        let c = consigne_fichier(&refs);
        for attendu in [r"C:\T\travail\001-a.md", r"C:\T\original\001-a\texte.txt", r"C:\T\original\001-a\page-001.png",
                        r"C:\T\travail\002-b.md", "original indisponible", "Ne lance aucune commande",
                        "Ne modifie que ces fichiers .md", "N'invente ni ne supprime aucun contenu",
                        "sauf dans les citations", "compte rendu bref en français"] {
            assert!(c.contains(attendu), "{attendu}");
        }
        assert!(CONSIGNE_COURTE.len() < 200);
    }

    #[test]
    fn noms_de_travail_uniques() {
        assert_eq!(nom_travail(1, Path::new(r"C:\A\cours.md")), "001-cours.md");
        assert_ne!(nom_travail(1, Path::new(r"C:\A\cours.md")), nom_travail(2, Path::new(r"C:\B\cours.md")));
    }

    #[test]
    fn recopie_seulement_si_modifie() {
        let d = DossierTest::nouveau("recopie");
        let cible = d.0.join("cours.md");
        let travail = d.0.join("001-cours.md");
        std::fs::write(&cible, "# Avant").unwrap();
        std::fs::write(&travail, "# Avant").unwrap();
        let avant = b"# Avant".to_vec();
        assert_eq!(recopier_si_modifie(&travail, &cible, &avant).unwrap(), false);
        std::fs::write(&travail, "# Après").unwrap();
        assert_eq!(recopier_si_modifie(&travail, &cible, &avant).unwrap(), true);
        assert_eq!(std::fs::read_to_string(&cible).unwrap(), "# Après");
        assert!(!d.0.join("cours.md.convertisseur-tmp").exists());
        // .md modifié à la main pendant la relecture : la copie relue ne l'écrase pas
        std::fs::write(&cible, "# Corrigé à la main").unwrap();
        std::fs::write(&travail, "# Relu").unwrap();
        assert!(recopier_si_modifie(&travail, &cible, "# Après".as_bytes()).is_err());
        assert_eq!(std::fs::read_to_string(&cible).unwrap(), "# Corrigé à la main");
    }

    #[test]
    fn recopie_sans_toucher_au_fichier_tmp_de_l_utilisateur() {
        let d = DossierTest::nouveau("recopie-tmp");
        let cible = d.0.join("cours.md");
        let travail = d.0.join("001-cours.md");
        std::fs::write(&cible, "# Avant").unwrap();
        std::fs::write(&travail, "# Après").unwrap();
        std::fs::write(d.0.join("cours.md.tmp"), "fichier de l'utilisateur").unwrap();
        // reste d'une recopie arrêtée brutalement
        std::fs::write(d.0.join("cours.md.convertisseur-tmp"), "moitié").unwrap();
        assert!(recopier_si_modifie(&travail, &cible, b"# Avant").unwrap());
        assert_eq!(std::fs::read_to_string(&cible).unwrap(), "# Après");
        assert_eq!(std::fs::read_to_string(d.0.join("cours.md.tmp")).unwrap(), "fichier de l'utilisateur");
        assert!(!d.0.join("cours.md.convertisseur-tmp").exists());
    }

    #[test]
    fn arguments_relecture_confinee() {
        let c = commande_relire(Path::new(r"C:\U\.local\bin\claude.exe"), Path::new(r"C:\T"));
        assert_eq!(c.get_program(), r"C:\U\.local\bin\claude.exe");
        assert_eq!(args(&c), vec![
            "-p", CONSIGNE_COURTE, "--restricted", "--strict-mcp-config", "--no-session-persistence",
            "--tools", "Read,Edit,Write,Glob,Grep", "--permission-mode", "acceptEdits",
            "--output-format", "stream-json", "--verbose",
        ]);
        assert!(!args(&c).iter().any(|a| a.contains("Bash") || a == "--add-dir"));
        assert_eq!(c.get_current_dir(), Some(Path::new(r"C:\T")));
    }
}
