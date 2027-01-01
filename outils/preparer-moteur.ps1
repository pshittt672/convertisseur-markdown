# Prépare le moteur intégré dans src-tauri\moteur\ (dossier exclu du dépôt) avant une construction.
#   - Python « embeddable » officiel (python.org), empreinte SHA-256 vérifiée ;
#   - bibliothèques installées depuis moteur\requirements.lock (empreintes vérifiées par pip) ;
#   - scripts du moteur ; Tesseract et ses langues fra/eng copiés depuis l'installation du poste ;
#   - licences des composants tiers, et sources de JBIG-KIT et GNU libiconv (GPL, LGPL), empreintes vérifiées.
# Usage :
#   powershell -ExecutionPolicy Bypass -File outils\preparer-moteur.ps1               # construit le moteur
#   powershell -ExecutionPolicy Bypass -File outils\preparer-moteur.ps1 -Verrouiller  # recalcule requirements.lock
param([switch]$Verrouiller)

$ErrorActionPreference = 'Stop'
$racine = Split-Path -Parent $PSScriptRoot
$moteurSrc = Join-Path $racine 'moteur'
$sortie = Join-Path $racine 'src-tauri\moteur'
$verrou = Join-Path $moteurSrc 'requirements.lock'

$PY_VERSION = '3.14.10'
$PY_URL = "https://www.python.org/ftp/python/$PY_VERSION/python-$PY_VERSION-embed-amd64.zip"
# Empreinte publiée sur https://www.python.org/downloads/release/python-31410/ (relevée le 30/11/2026)
$PY_SHA256 = '90905e64a840557d8c1bc4f5b74db3d7ee85e3ffb217611cac1c7813acea4159'
$PIP_CIBLE = @('--only-binary=:all:', '--platform', 'win_amd64', '--python-version', '3.14',
               '--implementation', 'cp', '--abi', 'cp314')

# Bibliothèques exigées par MarkItDown mais inutiles au moteur (Magika est remplacé par un module
# neutre dans convertir.py) : exclues du verrou pour alléger le logiciel d'environ 50 Mo.
# Idem pour le module de mise en page de PyMuPDF 2.1 (pymupdf_layout, pymupdf4llm et leurs dépendances),
# déclaré obligatoire mais jamais appelé par le moteur (seules les fonctions de base de PyMuPDF servent).
$EXCLUS = @('magika', 'onnxruntime', 'flatbuffers', 'protobuf', 'sympy', 'mpmath', 'coloredlogs', 'humanfriendly',
            'pymupdf_layout', 'pymupdf4llm', 'networkx', 'numpy', 'pyyaml', 'psutil', 'tabulate')

$TESSERACT = 'C:\Program Files\Tesseract-OCR'
# DLL réellement importées par tesseract.exe (table d'import, calculée le 30/11/2026 pour Tesseract 5.4.0)
$TESS_DLL = @('libarchive-13.dll', 'libb2-1.dll', 'libbz2-1.dll', 'libcrypto-3-x64.dll', 'libdeflate.dll',
              'libexpat-1.dll', 'libgcc_s_seh-1.dll', 'libgif-7.dll', 'libiconv-2.dll', 'libjbig-0.dll',
              'libjpeg-8.dll', 'libleptonica-6.dll', 'libLerc.dll', 'liblz4.dll', 'liblzma-5.dll',
              'libopenjp2-7.dll', 'libpng16-16.dll', 'libsharpyuv-0.dll', 'libstdc++-6.dll',
              'libtesseract-5.dll', 'libtiff-6.dll', 'libwebp-7.dll', 'libwebpmux-3.dll',
              'libwinpthread-1.dll', 'libzstd.dll', 'zlib1.dll')

# Sources exigées par la GPL (JBIG-KIT) et la LGPL (GNU libiconv) pour les DLL de Tesseract, à la version livrée.
# Empreintes relevées le 30/11/2026 : voir moteur\sources-tierces\LISEZMOI.md.
$SOURCES_TIERCES = @(
    @{ Nom = 'mingw-w64-jbigkit-2.1-5.src.tar.zst'
       Url = 'https://repo.msys2.org/mingw/sources/mingw-w64-jbigkit-2.1-5.src.tar.zst'
       Sha256 = '402e264e13ffd10424d3217e83076d9e1e3ab0db16303a33d42a4bd4cda4088b' },
    @{ Nom = 'libiconv-1.17.tar.gz'
       Url = 'https://ftp.gnu.org/pub/gnu/libiconv/libiconv-1.17.tar.gz'
       Sha256 = '8f74213b56238c85a50a5329f77e06198771e70dd9a739779f4c02f65d971313' }
)

function Etape($texte) { Write-Host "`n== $texte" -ForegroundColor Cyan }

# Python du poste (sert seulement à lancer pip pendant la préparation)
$pyPoste = (Get-Command python -ErrorAction SilentlyContinue).Source
if (-not $pyPoste) { throw 'Python introuvable sur ce poste : il sert à lancer pip pendant la préparation.' }

$tmp = Join-Path ([IO.Path]::GetTempPath()) ("preparer-moteur-" + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $tmp | Out-Null
try {
    if ($Verrouiller) {
        Etape 'Téléchargement des bibliothèques pour calculer leurs empreintes'
        & $pyPoste -m pip download -r (Join-Path $moteurSrc 'requirements.txt') -c (Join-Path $moteurSrc 'contraintes.txt') @PIP_CIBLE -d $tmp --quiet
        if ($LASTEXITCODE -ne 0) { throw 'pip download a échoué.' }
        $lignes = @('# Produit par outils\preparer-moteur.ps1 -Verrouiller : ne pas modifier à la main.')
        foreach ($roue in Get-ChildItem $tmp -Filter *.whl | Sort-Object Name) {
            $morceaux = $roue.Name.Split('-')
            if ($EXCLUS -contains $morceaux[0].ToLower()) { continue }
            $hash = (Get-FileHash $roue.FullName -Algorithm SHA256).Hash.ToLower()
            $lignes += "$($morceaux[0])==$($morceaux[1]) --hash=sha256:$hash"
        }
        [IO.File]::WriteAllLines($verrou, $lignes, (New-Object Text.UTF8Encoding $false))
        Write-Host "$($lignes.Count - 1) bibliothèques verrouillées dans $verrou"
        return
    }

    if (-not (Test-Path $verrou)) { throw 'requirements.lock absent : lancez d''abord ce script avec -Verrouiller.' }
    if (-not (Test-Path (Join-Path $TESSERACT 'tesseract.exe'))) {
        throw "Tesseract introuvable dans $TESSERACT (poste de développement : winget install --id UB-Mannheim.TesseractOCR -e)."
    }

    Etape 'Nettoyage de src-tauri\moteur'
    if (Test-Path $sortie) { Remove-Item -LiteralPath $sortie -Recurse -Force }
    New-Item -ItemType Directory -Path $sortie | Out-Null

    Etape "Python $PY_VERSION embeddable"
    $zip = Join-Path $tmp 'python.zip'
    Invoke-WebRequest -Uri $PY_URL -OutFile $zip -UseBasicParsing
    $hash = (Get-FileHash $zip -Algorithm SHA256).Hash.ToLower()
    if ($hash -ne $PY_SHA256) { throw "Empreinte de l'archive Python inattendue ($hash) : arrêt." }
    Expand-Archive -LiteralPath $zip -DestinationPath (Join-Path $sortie 'python')
    # Chemins de recherche du Python intégré : sa bibliothèque standard, ses bibliothèques, les scripts.
    # « import site » reste désactivé : aucun dossier de l'utilisateur n'est lu.
    $pth = Get-ChildItem (Join-Path $sortie 'python') -Filter 'python*._pth' | Select-Object -First 1
    $zipStd = (Get-ChildItem (Join-Path $sortie 'python') -Filter 'python3*.zip' | Select-Object -First 1).Name
    [IO.File]::WriteAllLines($pth.FullName, @($zipStd, '.', '..\site-packages', '..\scripts'), (New-Object Text.UTF8Encoding $false))

    Etape 'Bibliothèques (empreintes vérifiées)'
    & $pyPoste -m pip install --require-hashes --no-deps @PIP_CIBLE --target (Join-Path $sortie 'site-packages') -r $verrou --quiet --disable-pip-version-check
    if ($LASTEXITCODE -ne 0) { throw 'pip install a échoué.' }

    Etape 'Scripts du moteur'
    $scripts = New-Item -ItemType Directory -Path (Join-Path $sortie 'scripts')
    foreach ($f in 'convertir.py', 'mise_en_page.py', 'diagnostic.py', 'reference.py', 'controle.py', 'garde.py', 'MOTEUR_VERSION') {
        Copy-Item -LiteralPath (Join-Path $moteurSrc $f) -Destination $scripts
    }

    Etape 'Tesseract (exécutable, DLL nécessaires, langues fra et eng)'
    $tess = New-Item -ItemType Directory -Path (Join-Path $sortie 'tesseract')
    Copy-Item -LiteralPath (Join-Path $TESSERACT 'tesseract.exe') -Destination $tess
    foreach ($dll in $TESS_DLL) { Copy-Item -LiteralPath (Join-Path $TESSERACT $dll) -Destination $tess }
    $tessdata = New-Item -ItemType Directory -Path (Join-Path $tess 'tessdata')
    foreach ($l in 'fra.traineddata', 'eng.traineddata') {
        Copy-Item -LiteralPath (Join-Path $TESSERACT "tessdata\$l") -Destination $tessdata
    }

    Etape 'Licences des composants tiers'
    $lic = New-Item -ItemType Directory -Path (Join-Path $sortie 'licences')
    Copy-Item -LiteralPath (Join-Path $sortie 'python\LICENSE.txt') -Destination (Join-Path $lic 'python-LICENSE.txt')
    foreach ($info in Get-ChildItem (Join-Path $sortie 'site-packages') -Directory -Filter '*.dist-info') {
        $fichiers = @(Get-ChildItem $info.FullName -Recurse -File | Where-Object { $_.Name -match '^(LICEN[CS]E|COPYING|NOTICE)' })
        if ($fichiers.Count -gt 0) {
            $dest = New-Item -ItemType Directory -Path (Join-Path $lic ($info.Name -replace '\.dist-info$', ''))
            foreach ($f in $fichiers) { Copy-Item -LiteralPath $f.FullName -Destination $dest }
        }
    }
    if (Test-Path (Join-Path $moteurSrc 'licences')) {
        Copy-Item -Path (Join-Path $moteurSrc 'licences\*') -Destination $lic -Recurse
    }

    Etape 'Sources des composants sous GPL et LGPL (empreintes vérifiées)'
    $src = New-Item -ItemType Directory -Path (Join-Path $sortie 'sources-tierces')
    Copy-Item -Path (Join-Path $moteurSrc 'sources-tierces\*') -Destination $src -Recurse
    foreach ($s in $SOURCES_TIERCES) {
        $dest = Join-Path $src $s.Nom
        Invoke-WebRequest -Uri $s.Url -OutFile $dest -UseBasicParsing
        $h = (Get-FileHash $dest -Algorithm SHA256).Hash.ToLower()
        if ($h -ne $s.Sha256) { throw "Empreinte inattendue pour $($s.Nom) ($h) : arrêt." }
    }

    Etape 'Nettoyage des fichiers inutiles'
    Get-ChildItem $sortie -Recurse -Directory -Filter '__pycache__' | Remove-Item -Recurse -Force
    # Programmes en ligne de commande des bibliothèques, fichiers de développement de MuPDF,
    # modèles de mise en page de PyMuPDF (utilisés seulement par pymupdf4llm, que le moteur n'appelle pas)
    foreach ($inutile in 'site-packages\bin', 'site-packages\pymupdf\mupdf-devel', 'site-packages\pymupdf\layout') {
        $p = Join-Path $sortie $inutile
        if (Test-Path $p) { Remove-Item -LiteralPath $p -Recurse -Force }
    }

    $taille = (Get-ChildItem $sortie -Recurse -File | Measure-Object Length -Sum).Sum
    Write-Host ("`nMoteur prêt dans {0} : {1:N0} Mo" -f $sortie, ($taille / 1MB)) -ForegroundColor Green
}
finally {
    Remove-Item -LiteralPath $tmp -Recurse -Force -ErrorAction SilentlyContinue
}
