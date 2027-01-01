//! Lancement du moteur de conversion intégré (Python embarqué dans les ressources du logiciel).
//!
//! Le programme lancé est toujours le Python intégré, avec des arguments séparés (jamais de shell)
//! et un environnement contrôlé : aucune variable PYTHON* du poste n'est transmise.

use std::ffi::OsString;
use std::path::PathBuf;
use std::process::Command;

/// Taille maximale de la ligne de commande d'un lot (Windows plafonne vers 32 000 caractères).
pub const LIMITE_LIGNE_COMMANDE: usize = 24_000;

/// Emplacements du moteur intégré, à partir de son dossier racine (`<ressources>/moteur`).
#[derive(Debug, Clone)]
pub struct Moteur {
    pub racine: PathBuf,
}

/// Retire le préfixe « \\?\ » d'un chemin local (Tauri le renvoie ; Tesseract ne le comprend pas).
/// Un chemin réseau « \\?\UNC\… » est laissé tel quel.
pub fn chemin_simple(p: PathBuf) -> PathBuf {
    let texte = p.to_string_lossy();
    match texte.strip_prefix(r"\\?\") {
        Some(reste) if !reste.starts_with("UNC\\") => PathBuf::from(reste),
        _ => p,
    }
}

impl Moteur {
    /// Moteur dont la racine est donnée par Tauri (chemin des ressources), mise sous forme simple.
    pub fn depuis_ressources(racine: PathBuf) -> Self {
        Moteur { racine: chemin_simple(racine) }
    }

    pub fn python(&self) -> PathBuf {
        self.racine.join("python").join("python.exe")
    }
    pub fn script(&self, nom: &str) -> PathBuf {
        self.racine.join("scripts").join(nom)
    }
    pub fn tesseract(&self) -> PathBuf {
        self.racine.join("tesseract").join("tesseract.exe")
    }
    pub fn tessdata(&self) -> PathBuf {
        self.racine.join("tesseract").join("tessdata")
    }

    fn commande(&self, script: &str) -> Command {
        let mut c = Command::new(self.python());
        c.args(["-I", "-S"]).arg(self.script(script)).arg("--json");
        c.env_clear().envs(environnement(std::env::vars_os()));
        sans_console(&mut c);
        c
    }

    /// Commande de conversion : `python -I -S convertir.py --json --tesseract … --tessdata … [--forcer] fichiers…`.
    pub fn commande_convertir(&self, fichiers: &[PathBuf], forcer: bool) -> Command {
        let mut c = self.commande("convertir.py");
        c.arg("--tesseract").arg(self.tesseract()).arg("--tessdata").arg(self.tessdata());
        if forcer {
            c.arg("--forcer");
        }
        c.arg("--").args(fichiers); // « -- » : aucun nom de fichier lu comme une option
        c
    }

    /// Préparation de l'original pour la relecture : `python -I -S reference.py --json --sortie DOSSIER -- document`.
    pub fn commande_reference(&self, source: &std::path::Path, sortie: &std::path::Path) -> Command {
        let mut c = self.commande("reference.py");
        c.arg("--sortie").arg(sortie).arg("--").arg(source);
        c
    }

    /// Contrôle d'un .md relu face à son original, sans IA :
    /// `python -I -S controle.py --json --source DOCUMENT --md FICHIER [--debut N --fin N]`.
    pub fn commande_controler(&self, source: &std::path::Path, md: &std::path::Path, pages: Option<(u32, u32)>) -> Command {
        let mut c = self.commande("controle.py");
        c.arg("--source").arg(source).arg("--md").arg(md);
        if let Some((debut, fin)) = pages {
            c.args(["--debut", &debut.to_string(), "--fin", &fin.to_string()]);
        }
        c
    }

    /// Commande de diagnostic : `python -I -S diagnostic.py --json fichiers.md…`.
    pub fn commande_diagnostiquer(&self, mds: &[PathBuf]) -> Command {
        let mut c = self.commande("diagnostic.py");
        c.arg("--").args(mds);
        c
    }
}

/// Masque la fenêtre de console du programme lancé (Windows).
pub fn sans_console(c: &mut Command) {
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        const CREATE_NO_WINDOW: u32 = 0x0800_0000;
        c.creation_flags(CREATE_NO_WINDOW);
    }
    #[cfg(not(windows))]
    let _ = c;
}

/// Environnement transmis au moteur : celui du poste sans aucune variable PYTHON*, plus les nôtres.
pub fn environnement(base: impl Iterator<Item = (OsString, OsString)>) -> Vec<(OsString, OsString)> {
    let mut env: Vec<(OsString, OsString)> = base
        .filter(|(cle, _)| !cle.to_string_lossy().to_ascii_uppercase().starts_with("PYTHON"))
        .collect();
    for (cle, valeur) in [("PYTHONNOUSERSITE", "1"), ("PYTHONDONTWRITEBYTECODE", "1"), ("PYTHONIOENCODING", "utf-8")] {
        env.push((OsString::from(cle), OsString::from(valeur)));
    }
    env
}

/// Découpe une liste de fichiers en lots dont la ligne de commande reste sous `limite` caractères.
pub fn lots(fichiers: &[PathBuf], limite: usize) -> Vec<Vec<PathBuf>> {
    let mut resultat: Vec<Vec<PathBuf>> = Vec::new();
    let mut courant: Vec<PathBuf> = Vec::new();
    let mut longueur = 0;
    for f in fichiers {
        let l = f.as_os_str().len() + 3; // guillemets et espace
        if !courant.is_empty() && longueur + l > limite {
            resultat.push(std::mem::take(&mut courant));
            longueur = 0;
        }
        courant.push(f.clone());
        longueur += l;
    }
    if !courant.is_empty() {
        resultat.push(courant);
    }
    resultat
}

/// Ligne au format du moteur signalant l'échec d'un fichier resté sans réponse (plantage du moteur).
pub fn ligne_echec(source: &std::path::Path, message: &str) -> String {
    serde_json::json!({
        "source": source, "cible": source.with_extension("md"), "statut": "echec",
        "methode": null, "avertissement": null, "erreur": message, "alertes": [],
    })
    .to_string()
}

#[cfg(windows)]
mod groupe {
    //! Job Object Windows : tous les programmes lancés (et ceux qu'ils lancent) y sont rattachés ;
    //! le terminer les arrête tous, et la fermeture du logiciel le termine automatiquement.
    use std::os::windows::io::AsRawHandle;
    use std::sync::Mutex;
    use windows_sys::Win32::Foundation::{CloseHandle, HANDLE};
    use windows_sys::Win32::System::JobObjects::{
        AssignProcessToJobObject, CreateJobObjectW, JobObjectExtendedLimitInformation, SetInformationJobObject,
        TerminateJobObject, JOBOBJECT_EXTENDED_LIMIT_INFORMATION, JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE,
        JOB_OBJECT_LIMIT_PROCESS_MEMORY,
    };

    static GROUPE: Mutex<usize> = Mutex::new(0);
    /// Plafond de mémoire par programme lancé (filet de sécurité contre un document piégé).
    const MEMOIRE_MAX_PAR_PROGRAMME: usize = 3 * 1024 * 1024 * 1024;

    fn creer() -> HANDLE {
        unsafe {
            let job = CreateJobObjectW(std::ptr::null(), std::ptr::null());
            if !job.is_null() {
                let mut info: JOBOBJECT_EXTENDED_LIMIT_INFORMATION = std::mem::zeroed();
                // fermeture du logiciel = arrêt de tout le groupe ; 3 Go de mémoire au plus par programme
                info.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE | JOB_OBJECT_LIMIT_PROCESS_MEMORY;
                info.ProcessMemoryLimit = MEMOIRE_MAX_PAR_PROGRAMME;
                SetInformationJobObject(job, JobObjectExtendedLimitInformation, &info as *const _ as *const _,
                    std::mem::size_of::<JOBOBJECT_EXTENDED_LIMIT_INFORMATION>() as u32);
            }
            job
        }
    }

    pub fn rattacher(enfant: &std::process::Child) {
        if let Ok(mut g) = GROUPE.lock() {
            if *g == 0 {
                *g = creer() as usize;
            }
            if *g != 0 {
                unsafe { AssignProcessToJobObject(*g as HANDLE, enfant.as_raw_handle() as HANDLE); }
            }
        }
    }

    pub fn arreter() {
        if let Ok(mut g) = GROUPE.lock() {
            if *g != 0 {
                unsafe {
                    TerminateJobObject(*g as HANDLE, 1);
                    CloseHandle(*g as HANDLE);
                }
                *g = 0; // un nouveau groupe sera créé au prochain lancement
            }
        }
    }
}

/// Rattache un programme lancé au groupe du logiciel (Windows).
pub fn rattacher_au_groupe(enfant: &std::process::Child) {
    #[cfg(windows)]
    groupe::rattacher(enfant);
    #[cfg(not(windows))]
    let _ = enfant;
}

/// Arrête tous les programmes du groupe, y compris ceux qu'ils ont lancés (Tesseract…).
pub fn arreter_le_groupe() {
    #[cfg(windows)]
    groupe::arreter();
}

/// Durée maximale d'un lot de diagnostic : 30 s, plus 5 s par fichier.
pub fn delai_diagnostic(fichiers: usize) -> std::time::Duration {
    std::time::Duration::from_secs(30 + 5 * fichiers as u64)
}

/// Attend la fin d'un programme lancé avec sa sortie standard redirigée, au plus `delai`.
/// Au-delà, le programme est arrêté. Renvoie ce qu'il a écrit et `true` si le délai a été dépassé.
pub fn attendre_avec_delai(mut enfant: std::process::Child, delai: std::time::Duration) -> (String, bool) {
    use std::io::Read;
    let lecteur = enfant.stdout.take().map(|mut flux| {
        std::thread::spawn(move || {
            let mut octets = Vec::new();
            let _ = flux.read_to_end(&mut octets);
            String::from_utf8_lossy(&octets).into_owned()
        })
    });
    let debut = std::time::Instant::now();
    let mut depasse = false;
    loop {
        match enfant.try_wait() {
            Ok(Some(_)) | Err(_) => break,
            Ok(None) if debut.elapsed() >= delai => {
                depasse = true;
                let _ = enfant.kill();
                let _ = enfant.wait();
                break;
            }
            Ok(None) => std::thread::sleep(std::time::Duration::from_millis(50)),
        }
    }
    let sortie = lecteur.and_then(|l| l.join().ok()).unwrap_or_default();
    (sortie, depasse)
}

/// Une ligne de diagnostic avec `erreur` pour chaque fichier du lot dont le moteur n'a rien renvoyé.
pub fn diagnostics_manquants(lot: &[PathBuf], recus: &[serde_json::Value], message: &str) -> Vec<serde_json::Value> {
    let vus: std::collections::HashSet<String> = recus
        .iter()
        .filter_map(|v| v["cible"].as_str().map(|c| c.to_lowercase()))
        .collect();
    lot.iter()
        .map(|p| p.to_string_lossy().into_owned())
        .filter(|c| !vus.contains(&c.to_lowercase()))
        .map(|c| serde_json::json!({ "cible": c, "alertes": [], "erreur": message }))
        .collect()
}

/// Seules les lignes JSON du moteur sont transmises (une bibliothèque peut écrire un conseil sur la sortie).
pub fn est_ligne_json(ligne: &str) -> bool {
    ligne.trim_start().starts_with('{')
}

/// Recompose les lignes complètes d'un flux lu par morceaux (une ligne JSON peut être coupée en deux).
#[derive(Default)]
pub struct LecteurLignes {
    tampon: String,
}

impl LecteurLignes {
    pub fn pousser(&mut self, morceau: &str) -> Vec<String> {
        self.tampon.push_str(morceau);
        let mut lignes = Vec::new();
        while let Some(i) = self.tampon.find('\n') {
            let ligne: String = self.tampon.drain(..=i).collect();
            let ligne = ligne.trim_end_matches(['\n', '\r']).to_string();
            if !ligne.trim().is_empty() {
                lignes.push(ligne);
            }
        }
        lignes
    }

    pub fn terminer(&mut self) -> Option<String> {
        let reste = std::mem::take(&mut self.tampon);
        let reste = reste.trim_end_matches(['\n', '\r']);
        (!reste.trim().is_empty()).then(|| reste.to_string())
    }
}

/// Lit la sortie d'un programme jusqu'à sa fin et transmet chaque ligne JSON à `rappel` dès qu'elle est
/// complète (la fenêtre suit ainsi l'avancement document par document). Les autres lignes sont ignorées.
pub fn lire_lignes_json(flux: &mut impl std::io::Read, mut rappel: impl FnMut(String)) {
    let mut lecteur = LecteurLignes::default();
    let mut tampon = [0u8; 8192];
    let mut octets: Vec<u8> = Vec::new();
    loop {
        let n = match flux.read(&mut tampon) {
            Ok(0) | Err(_) => break,
            Ok(n) => n,
        };
        octets.extend_from_slice(&tampon[..n]);
        // ne décoder que la partie UTF-8 complète (un caractère peut être coupé entre deux lectures)
        let valide = match std::str::from_utf8(&octets) {
            Ok(_) => octets.len(),
            Err(e) => e.valid_up_to(),
        };
        let texte = String::from_utf8_lossy(&octets[..valide]).into_owned();
        octets.drain(..valide);
        for ligne in lecteur.pousser(&texte) {
            if est_ligne_json(&ligne) {
                rappel(ligne);
            }
        }
    }
    if let Some(ligne) = lecteur.terminer().filter(|l| est_ligne_json(l)) {
        rappel(ligne);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn moteur() -> Moteur {
        Moteur { racine: PathBuf::from(r"C:\Programmes\Convertisseur\moteur") }
    }

    fn args(c: &Command) -> Vec<String> {
        c.get_args().map(|a| a.to_string_lossy().into_owned()).collect()
    }

    #[test]
    fn arguments_sans_shell() {
        let m = moteur();
        let f = vec![PathBuf::from(r"C:\Docs\Cours d’été & co.pdf"), PathBuf::from(r"C:\Docs\b.docx")];
        let c = m.commande_convertir(&f, false);
        assert_eq!(c.get_program(), m.python().as_os_str());
        let a = args(&c);
        assert_eq!(&a[..4], &["-I", "-S", &m.script("convertir.py").to_string_lossy(), "--json"]);
        assert!(a.contains(&"--tesseract".to_string()));
        assert!(a.contains(&m.tesseract().to_string_lossy().into_owned()));
        assert!(a.contains(&m.tessdata().to_string_lossy().into_owned()));
        assert!(!a.contains(&"--forcer".to_string()));
        // chaque fichier est un argument à part entière, caractères spéciaux compris
        // « -- » : un fichier nommé « --forcer.pdf » ne peut pas être pris pour une option
        assert_eq!(&a[a.len() - 3..], &["--", r"C:\Docs\Cours d’été & co.pdf", r"C:\Docs\b.docx"]);
        assert!(m.commande_convertir(&f, true).get_args().any(|x| x == "--forcer"));
    }

    #[test]
    fn diagnostic_sans_shell() {
        let m = moteur();
        let c = m.commande_diagnostiquer(&[PathBuf::from(r"C:\Docs\a.md")]);
        assert_eq!(c.get_program(), m.python().as_os_str());
        assert_eq!(args(&c), vec!["-I".to_string(), "-S".into(),
            m.script("diagnostic.py").to_string_lossy().into_owned(), "--json".into(), "--".into(), r"C:\Docs\a.md".into()]);
    }

    #[test]
    fn commande_de_preparation_de_l_original() {
        let m = moteur();
        let c = m.commande_reference(&PathBuf::from(r"C:\Cours\a.pdf"), &PathBuf::from(r"C:\Tmp\ref"));
        assert_eq!(c.get_program(), m.python().as_os_str());
        assert_eq!(args(&c), vec!["-I".to_string(), "-S".into(),
            m.script("reference.py").to_string_lossy().into_owned(), "--json".into(),
            "--sortie".into(), r"C:\Tmp\ref".into(), "--".into(), r"C:\Cours\a.pdf".into()]);
    }

    #[test]
    fn commande_de_controle() {
        let m = moteur();
        let c = m.commande_controler(&PathBuf::from(r"C:\Cours\a.pdf"), &PathBuf::from(r"C:\Tmp\a.md"), Some((11, 20)));
        assert_eq!(args(&c), vec!["-I".to_string(), "-S".into(),
            m.script("controle.py").to_string_lossy().into_owned(), "--json".into(),
            "--source".into(), r"C:\Cours\a.pdf".into(), "--md".into(), r"C:\Tmp\a.md".into(),
            "--debut".into(), "11".into(), "--fin".into(), "20".into()]);
    }

    #[test]
    fn environnement_controle() {
        let base = vec![
            (OsString::from("PATH"), OsString::from(r"C:\Windows")),
            (OsString::from("PYTHONPATH"), OsString::from(r"C:\piege")),
            (OsString::from("PYTHONHOME"), OsString::from(r"C:\piege")),
            (OsString::from("pythonstartup"), OsString::from(r"C:\piege\x.py")),
        ];
        let env = environnement(base.into_iter());
        let cle = |k: &str| env.iter().find(|(c, _)| c.to_string_lossy().eq_ignore_ascii_case(k)).map(|(_, v)| v.clone());
        assert_eq!(cle("PATH"), Some(OsString::from(r"C:\Windows")));
        assert_eq!(cle("PYTHONPATH"), None);
        assert_eq!(cle("PYTHONHOME"), None);
        assert_eq!(cle("PYTHONSTARTUP"), None);
        assert_eq!(cle("PYTHONNOUSERSITE"), Some(OsString::from("1")));
        assert_eq!(cle("PYTHONDONTWRITEBYTECODE"), Some(OsString::from("1")));
        assert_eq!(cle("PYTHONIOENCODING"), Some(OsString::from("utf-8")));
    }

    #[test]
    fn lots_sous_la_limite() {
        let f: Vec<PathBuf> = (0..100).map(|i| PathBuf::from(format!(r"C:\Dossier\document-{i:03}.pdf"))).collect();
        let l = lots(&f, 300);
        assert!(l.len() > 1);
        assert_eq!(l.iter().map(|x| x.len()).sum::<usize>(), 100);
        for lot in &l {
            let total: usize = lot.iter().map(|p| p.as_os_str().len() + 3).sum();
            assert!(total <= 300, "lot trop long : {total}");
        }
        assert_eq!(lots(&f[..2], 300).len(), 1);
        assert!(lots(&[], 300).is_empty());
    }

    #[test]
    fn ligne_d_echec_au_format_du_moteur() {
        let l = ligne_echec(&PathBuf::from(r"C:\Cours\a.pdf"), "Le moteur s'est arrêté.");
        let v: serde_json::Value = serde_json::from_str(&l).unwrap();
        assert_eq!(v["source"], r"C:\Cours\a.pdf");
        assert_eq!(v["cible"], r"C:\Cours\a.md");
        assert_eq!(v["statut"], "echec");
        assert_eq!(v["erreur"], "Le moteur s'est arrêté.");
        assert!(v["alertes"].as_array().unwrap().is_empty());
    }

    #[cfg(windows)]
    #[test]
    fn arreter_le_groupe_tue_le_programme_et_ses_enfants() {
        // python lance un petit-enfant qui dort : arrêter le groupe doit tout terminer rapidement
        let mut c = Command::new("python");
        c.args(["-c", "import subprocess,sys,time; subprocess.Popen([sys.executable,'-c','import time; time.sleep(60)']); time.sleep(60)"]);
        let Ok(mut enfant) = c.spawn() else { eprintln!("python absent : test ignoré"); return; };
        rattacher_au_groupe(&enfant);
        std::thread::sleep(std::time::Duration::from_millis(800));
        let debut = std::time::Instant::now();
        arreter_le_groupe();
        let _ = enfant.wait();
        assert!(debut.elapsed() < std::time::Duration::from_secs(5));
    }

    #[test]
    fn delai_du_diagnostic_selon_le_nombre_de_fichiers() {
        assert_eq!(delai_diagnostic(1), std::time::Duration::from_secs(35));
        assert_eq!(delai_diagnostic(10), std::time::Duration::from_secs(80));
    }

    #[test]
    fn attente_limitee_arrete_un_programme_trop_long() {
        let mut c = Command::new("python");
        c.args(["-c", "import time; print('{\"cible\": \"a\"}', flush=True); time.sleep(60)"])
            .stdin(std::process::Stdio::null())
            .stdout(std::process::Stdio::piped());
        let Ok(enfant) = c.spawn() else { eprintln!("python absent : test ignoré"); return; };
        let debut = std::time::Instant::now();
        let (sortie, depasse) = attendre_avec_delai(enfant, std::time::Duration::from_secs(3));
        assert!(depasse, "le délai aurait dû être dépassé");
        assert!(debut.elapsed() < std::time::Duration::from_secs(10), "{:?}", debut.elapsed());
        assert!(sortie.contains("\"cible\""), "ce qui a été écrit avant l'arrêt est gardé : {sortie}");
    }

    #[test]
    fn attente_limitee_rend_toute_la_sortie() {
        let mut c = Command::new("python");
        c.args(["-c", "print('{\"cible\": \"a\"}'); print('{\"cible\": \"b\"}')"])
            .stdin(std::process::Stdio::null())
            .stdout(std::process::Stdio::piped());
        let Ok(enfant) = c.spawn() else { eprintln!("python absent : test ignoré"); return; };
        let (sortie, depasse) = attendre_avec_delai(enfant, std::time::Duration::from_secs(30));
        assert!(!depasse);
        assert_eq!(sortie.lines().filter(|l| est_ligne_json(l)).count(), 2);
    }

    #[test]
    fn diagnostics_manquants_signales() {
        let lot = vec![PathBuf::from(r"C:\A\un.md"), PathBuf::from(r"C:\A\deux.md")];
        let recus = vec![serde_json::json!({"cible": r"C:\a\UN.md", "alertes": []})];
        let manquants = diagnostics_manquants(&lot, &recus, "Diagnostic arrêté");
        assert_eq!(manquants.len(), 1);
        assert_eq!(manquants[0]["cible"], r"C:\A\deux.md");
        assert_eq!(manquants[0]["erreur"], "Diagnostic arrêté");
        assert!(manquants[0]["alertes"].as_array().unwrap().is_empty());
    }

    #[test]
    fn retire_le_prefixe_long_de_windows() {
        // Tesseract ne lit pas « \\?\C:\… » : le chemin du moteur doit être donné sous sa forme simple.
        assert_eq!(chemin_simple(PathBuf::from(r"\\?\C:\Dev\app\moteur")), PathBuf::from(r"C:\Dev\app\moteur"));
        assert_eq!(chemin_simple(PathBuf::from(r"C:\Dev\app\moteur")), PathBuf::from(r"C:\Dev\app\moteur"));
        // un chemin réseau en forme longue est laissé tel quel
        assert_eq!(chemin_simple(PathBuf::from(r"\\?\UNC\serveur\partage")), PathBuf::from(r"\\?\UNC\serveur\partage"));
        let m = Moteur::depuis_ressources(PathBuf::from(r"\\?\C:\Programmes\Conv\moteur"));
        assert!(!m.tessdata().to_string_lossy().starts_with(r"\\?\"));
    }

    #[test]
    fn ignore_les_lignes_non_json() {
        assert!(est_ligne_json("{\"statut\": \"ok\"}"));
        assert!(est_ligne_json("  {\"bilan\": {}}"));
        assert!(!est_ligne_json("Consider using the pymupdf_layout package for a greatly improved page layout analysis."));
        assert!(!est_ligne_json(""));
    }

    #[test]
    fn lit_lignes_json_partielles() {
        let mut l = LecteurLignes::default();
        assert!(l.pousser("{\"a\": 1").is_empty());
        assert_eq!(l.pousser("}\n{\"b\"").as_slice(), &["{\"a\": 1}".to_string()]);
        assert_eq!(l.pousser(": 2}\r\n\n").as_slice(), &["{\"b\": 2}".to_string()]);
        assert!(l.pousser("{\"c\": 3}").is_empty());
        assert_eq!(l.terminer(), Some("{\"c\": 3}".to_string()));
        assert_eq!(l.terminer(), None);
    }

    /// Flux lu morceau par morceau ; note, à chaque lecture, combien de lignes ont déjà été transmises.
    struct FluxParMorceaux {
        morceaux: Vec<&'static [u8]>,
        recues: std::rc::Rc<std::cell::RefCell<Vec<String>>>,
        vues_a_chaque_lecture: Vec<usize>,
    }
    impl std::io::Read for FluxParMorceaux {
        fn read(&mut self, buf: &mut [u8]) -> std::io::Result<usize> {
            self.vues_a_chaque_lecture.push(self.recues.borrow().len());
            if self.morceaux.is_empty() {
                return Ok(0);
            }
            let m = self.morceaux.remove(0);
            buf[..m.len()].copy_from_slice(m);
            Ok(m.len())
        }
    }

    #[test]
    fn chaque_ligne_est_transmise_des_qu_elle_arrive() {
        // conversion de 3 documents : le résultat du 1er doit partir avant que le moteur ait fini les suivants
        let recues = std::rc::Rc::new(std::cell::RefCell::new(Vec::new()));
        let mut flux = FluxParMorceaux {
            morceaux: vec![b"{\"source\": \"a\"}\n", b"Conseil d'une biblioth\xc3\xa8que\n{\"sou", b"rce\": \"b\"}\n{\"source\": \"c\"}"],
            recues: recues.clone(),
            vues_a_chaque_lecture: Vec::new(),
        };
        let r = recues.clone();
        lire_lignes_json(&mut flux, |ligne| r.borrow_mut().push(ligne));
        assert_eq!(*recues.borrow(), vec!["{\"source\": \"a\"}", "{\"source\": \"b\"}", "{\"source\": \"c\"}"]);
        // 2e lecture : la ligne « a » est déjà transmise ; 3e lecture : « b » ne l'est pas encore (coupée en deux)
        assert_eq!(flux.vues_a_chaque_lecture[..3], [0, 1, 1]);
    }
}
