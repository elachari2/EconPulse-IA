# PHASE 2 - Tickets

## TICKET 1 - Financial Data Sources & Collection Infrastructure

- **Objectif:** Construire une infrastructure de collecte interchangeable.
- **Description technique:** Interfaces `NewsProvider`/`MarketDataProvider`,
  factory, client HTTP avec retries/timeouts, providers NewsAPI, Finnhub,
  yfinance et mock, configuration par variables d'environnement.
- **Tâches:** Connecteurs, univers configurable, périodes, logs, gestion des
  erreurs/quota/réponses invalides, absence de secrets hardcodés.
- **Fichiers:** `econpulse/providers/`, `econpulse/config.py`, `.env.example`.
- **Critères d'acceptation:** Providers configurables; mode mock sans clé;
  erreurs API explicites; données normalisées sorties aux phases suivantes.
- **Tests:** Connexion factories, validation clé API, réponse vide/mock,
  erreurs HTTP/retries.
- **Résultat attendu:** Collecte réelle lorsque configurée et collecte démo
  sans accès externe.

## TICKET 2 - Cleaning, Normalisation & Enrichissement

- **Objectif:** Transformer les données brutes en structures fiables.
- **Description technique:** Nettoyage HTML/espaces, parsing de dates,
  coercition numérique, métadonnées symbole/entreprise/secteur et empreinte
  de déduplication SHA-256. Les réponses brutes sont conservées dans
  `raw_news`/`raw_market`; les lignes traitées sont conservées dans `news`
  `/`market` avec les indicateurs de qualité.
- **Tâches:** Nettoyage actualités, validation des URLs et timestamps,
  OHLCV, valeurs positives, cohérence High/Low, volume négatif,
  doublons, source, ajustement des prix et association univers.
- **Fichiers:** `econpulse/processing/`.
- **Critères d'acceptation:** Aucun titre/URL invalide; dates cohérentes;
  symboles normalisés; doublons supprimés; secteur/industrie associés.
- **Tests:** HTML, valeurs manquantes, doublons, symboles majuscules,
  URL invalide, date invalide, OHLCV incohérent et volume négatif.
- **Résultat attendu:** News et market data propres ou explicitement
  marquées invalides, enrichies et dédupliquées. Aucun champ manquant n'est
  remplacé par une valeur financière fictive.

## TICKET 3 - Stockage exploitable

- **Objectif:** Persister les données pour les modules suivants.
- **Description technique:** PostgreSQL relationnel pour Docker et SQLite
  pour les exécutions locales, avec clés primaires, upsert et lectures DataFrame.
- **Tâches:** Schéma metadata/news/market, écritures, lectures.
- **Fichiers:** `econpulse/storage/`, `econpulse/pipeline.py`,
  `compose.yaml`.
- **Critères d'acceptation:** Réexécution idempotente; lecture par symbole;
  chemin configurable; base créée automatiquement.
- **Tests:** Schéma, upsert, lecture news/market.
- **Résultat attendu:** Historique local exploitable sans réinstallation.

## TICKET 4 - Tests, Validation & Demonstration

- **Objectif:** Vérifier la fiabilité du pipeline et fournir une démonstration.
- **Description technique:** Tests unitaires des providers, HTTP, cleaners,
  déduplication, stockage, relances et pipeline CLI.
- **Tâches:** Couvrir les mocks, erreurs API, valeurs manquantes/malformées,
  doublons, persistance, documentation des variables et rapport de validation.
- **Fichiers:** `econpulse/pipeline.py`, `econpulse/cli.py`, `README.md`,
  `tests/`, `docs/VALIDATION_REPORT.md`.
- **Critères d'acceptation:** Les tests s'exécutent sans API externe;
  les erreurs sont testées; les relances sont idempotentes; les commandes et
  limitations sont documentées.
- **Tests:** Providers/factory, retries/quota, HTML, valeurs manquantes,
  OHLCV, déduplication, pipeline temporaire, stockage et relance.
- **Résultat attendu:** Une démonstration opérationnelle avec rapport vérifié.
