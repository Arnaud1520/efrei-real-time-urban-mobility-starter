# Real-Time Urban Mobility Intelligence — Paris

**Formation :** EFREI — Master 2 DE2 | **Enseignement :** Intégration Continue et Déploiement Continu (CI/CD) | **Projet individuel**

Plateforme de collecte, de traitement, d'historisation et de supervision temps réel de la flotte de vélos et trottinettes en libre-service **Dott** à Paris, enrichie par les données météorologiques **Open-Meteo**, avec chaîne CI/CD automatisée, cluster **Cassandra RF=3** et supervision technique **Prometheus / Grafana**.

---

## 1. Architecture Technique et Choix Technologiques

```text
  [API Dott GBFS Paris]   [API Open-Meteo]
            \                   /
             v                 v
      +-------------------------------+
      |   Pipeline ETL (Python)       |  <-- Architecture Médaillon (Bronze / Silver / Gold)
      +-------------------------------+
            |                   |
            v                   v
  +------------------+  +---------------------------------------+
  |   PostgreSQL     |  |   Cluster Apache Cassandra (RF = 3)   |
  | (État courant &  |  |   3 nœuds : node1, node2, node3       |
  |  référentiel)    |  |   (Snapshots historiques & séries)    |
  +------------------+  +---------------------------------------+
            \                   /
             v                 v
      +-------------------------------+        +-------------------------+
      |    API Backend FastAPI        | -----> |  Prometheus & Grafana   |
      | (/kpis, /vehicles, /history)  |        |  (Supervision technique)|
      +-------------------------------+        +-------------------------+
                     |
                     v
      +-------------------------------+
      |  Dashboard Streamlit & Folium |
      | (Carte OpenStreetMap & KPIs)  |
      +-------------------------------+
```

| Domaine | Technologie retenue | Justification technique |
| :--- | :--- | :--- |
| **Collecte & ETL** | Python 3.12, Pandas, Requests | Ingestion périodique résiliente selon une architecture Médaillon (`bronze`, `silver`, `gold`). |
| **Base relationnelle** | PostgreSQL 16 | Stockage de l'état instantané de la flotte (`vehicles_current`) et de la dernière météo pour des requêtes filtrées rapides. |
| **Base distribuée NoSQL** | Apache Cassandra 4.1 (3 nœuds, `RF=3`) | Historisation haute disponibilité des snapshots (`bronze_raw_ingestions`, `silver_vehicle_snapshots`, `gold_kpi_snapshots`). |
| **API Backend** | FastAPI & Uvicorn | Exposition REST typée, validation Pydantic, documentation OpenAPI (`/docs`), `/health` et `/metrics`. |
| **Dashboard métier** | Streamlit, Plotly, Folium (`OpenStreetMap`) | Visualisation opérationnelle interactive (carte de Paris, seuils batterie, courbes historiques). |
| **Qualité & CI/CD** | Pytest, SonarQube, Jenkins | Exécution automatisée des tests (couverture > 80 %), contrôle Quality Gate et publication sur Docker Hub. |
| **Conteneurs & Orchestration** | Docker, Docker Compose, Kubernetes (`k8s/`) | Images versionnées (`v1.0.0` et `latest`), déploiement reproductible sur VM distante (`mobility-prod`). |
| **Supervision** | Prometheus & Grafana | Collecte des métriques de santé, disponibilité des conteneurs/nœuds et performances API. |

---

## 2. Organisation du Dépôt

```text
efrei-real-time-urban-mobility-starter/
├── backend/                  # API REST FastAPI, accès PostgreSQL/Cassandra et métriques
├── data_pipeline/            # Pipeline ETL Médaillon (bronze.py, silver.py, gold.py, etl.py)
├── database/                 # Schémas d'initialisation init_postgres.sql et init_cassandra.cql
├── frontend/                 # Dashboard métier Streamlit + carte Folium OpenStreetMap
├── k8s/                      # Manifests Kubernetes (Namespace, StatefulSet Cassandra, Deployments, CronJob)
├── monitoring/               # Configuration Prometheus (prometheus.yml) et dashboards Grafana
├── tests/                    # Tests unitaires et d'intégration (pytest)
├── docker-compose.yml        # Environnement de développement local
├── docker-compose.cicd.yml   # Stack CI/CD locale (Jenkins + SonarQube)
├── docker-compose.prod.yml   # Fichier autonome de déploiement en production (VM distante)
├── Jenkinsfile               # Pipeline CI/CD complet (Tests -> SonarQube -> Docker Hub -> Déploiement)
├── sonar-project.properties  # Configuration de l'analyse qualité et couverture SonarQube
└── .env.example              # Modèle des variables d'environnement (sans valeurs secrètes)
```

---

## 3. Règles Métier et Stratégie de Stockage

* **Normalisation des données (`data_pipeline/silver.py`) :**
  * Batterie normalisée en pourcentage (`[0, 100]`) à partir de `current_fuel_percent * 100`.
  * Autonomie convertie en kilomètres (`current_range_meters / 1000`).
  * Classification batterie : **Critique** (`< 20 %`, rouge), **Faible** (`20 % à < 40 %`, orange), **Correct** (`>= 40 %`, vert).
  * **Règle de disponibilité :** un véhicule est considéré disponible lorsque `not is_disabled and not is_reserved` (indicateur opérationnel estimé à partir du flux GBFS, ne constituant pas une garantie commerciale).
* **Double stockage :**
  * **PostgreSQL** conserve uniquement le dernier état connu de chaque véhicule (`UPSERT` par `bike_id`) afin de garantir des temps de réponse faibles sur la carte et les filtres.
  * **Cassandra** conserve l'historique horodaté partitionné par date (`snapshot_date`) afin de tracer l'évolution temporelle de la flotte et garantir la tolérance aux pannes via la réplication `RF=3`.

---

## 4. Installation et Lancement

### Prérequis
* Docker & Docker Compose, Python 3.12+, Git.
* Copier `.env.example` vers `.env` en renseignant les paramètres locaux (aucun fichier `.env` réel n'est suivi par Git).

### Lancement en développement local
```bash
git clone https://github.com/Arnaud1520/efrei-real-time-urban-mobility-starter.git
cd efrei-real-time-urban-mobility-starter
git checkout dev

cp .env.example .env
docker compose up -d
```

### Déploiement en production (VM distante `10.97.0.48`)
La VM de production héberge uniquement le fichier `docker-compose.prod.yml` (renommé `docker-compose.yml` sur le serveur) afin d'éviter toute présence de code source ou de secrets sur la machine exposée :
```bash
docker compose pull
docker compose up -d
```
* **Dashboard Streamlit :** `http://10.97.0.48:8501`
* **API FastAPI & Swagger :** `http://10.97.0.48:8000/docs` (Health check : `/health`)
* **Prometheus :** `http://10.97.0.48:9090`
* **Grafana :** `http://10.97.0.48:3000`

### Déploiement Kubernetes (`k8s/`)
Les manifests déclaratifs sont disponibles dans `k8s/` (`00-namespace-config.yaml`, `01-databases.yaml` avec `StatefulSet` 3 réplicas et `service` headless, `02-etl-cronjob.yaml`, `03-backend-frontend.yaml`) :
```bash
kubectl apply -f k8s/
kubectl get pods,svc,pvc -n urban-mobility
```

---

## 5. Tests Automatisés et Qualité Logicielle (SonarQube)

* **Périmètre testé :** transformations ETL (`bronze`, `silver`, `gold`), règles métier de disponibilité/batterie, endpoints REST FastAPI (`/health`, `/kpis`, `/vehicles`, `/history`) et gestion des erreurs réseau.
* **Exécution locale :**
  ```bash
  pytest --cov=data_pipeline --cov=backend --cov-report=xml --cov-report=term-missing
  ```
* **Résultat :** couverture supérieure au seuil exigé de **80 %** (environ 90 % sur le périmètre applicatif) et **Quality Gate SonarQube : `Passed`** (0 bug bloquant, 0 vulnérabilité). Les dossiers de configuration (`k8s/`, `monitoring/`, `tests/`) sont exclus du calcul de couverture dans `sonar-project.properties`.

---

## 6. Pipeline CI/CD Jenkins et Docker Hub

Le `Jenkinsfile` orchestre automatiquement les étapes suivantes à chaque push sur la branche `dev` :
1. **Checkout :** récupération du code depuis le fork GitHub (`dev`).
2. **Préparation & Tests :** création de l'environnement Python, exécution de `pytest` et génération de `coverage.xml`.
3. **Analyse Qualité SonarQube :** envoi des métriques et blocage du pipeline si le **Quality Gate** échoue (`waitForQualityGate abortPipeline: true`).
4. **Build & Push Docker Hub :** construction des 3 images versionnées (`v1.0.0` et `latest`) et publication sur Docker Hub :
   * `arnaud20/urban-mobility-backend:v1.0.0` (`latest`) — [Docker Hub](https://hub.docker.com/r/arnaud20/urban-mobility-backend)
   * `arnaud20/urban-mobility-frontend:v1.0.0` (`latest`) — [Docker Hub](https://hub.docker.com/r/arnaud20/urban-mobility-frontend)
   * `arnaud20/urban-mobility-etl:v1.0.0` (`latest`) — [Docker Hub](https://hub.docker.com/r/arnaud20/urban-mobility-etl)
5. **Déploiement & Vérification :** mise à jour des conteneurs sur la VM distante et vérification de l'endpoint `/health`.

**Credentials configurés dans Jenkins (sans valeurs en clair) :** `github-credentials`, `sonarqube-token`, `dockerhub-credentials`, `prod-ssh-key`.

### Procédure de mise à jour et de rollback
* **Mise à jour :** cibler le nouveau tag versionné (ex. `v1.1.0`) dans `docker-compose.prod.yml` (ou `k8s/03-backend-frontend.yaml`), puis exécuter `docker compose pull && docker compose up -d` (ou `kubectl rollout status deployment/backend -n urban-mobility`).
* **Rollback :** rétablir le tag précédent (`v1.0.0`) dans le manifeste et relancer `docker compose up -d` (ou `kubectl rollout undo deployment/backend -n urban-mobility`).

---

## 7. Réplication Cassandra (`RF=3`) et Tests de Cohérence

### Configuration et topologie
Le keyspace `urban_mobility` est configuré avec un **facteur de réplication `RF = 3`** sur un cluster de **3 nœuds distincts** (`mobility-cassandra-1`, `mobility-cassandra-2`, `mobility-cassandra-3`) :
```cql
CREATE KEYSPACE urban_mobility
WITH replication = {'class': 'NetworkTopologyStrategy', 'datacenter1': '3'}
AND durable_writes = true;
```
* **Facteur de réplication (`RF`) :** définit le nombre total de copies d'une donnée stockées sur différents nœuds du cluster ($RF = 3 \rightarrow$ chaque donnée est répliquée sur les 3 nœuds, `Owns (effective) = 100.0%`).
* **Niveau de cohérence (`Consistency Level`) :** définit le nombre minimum de réplicas devant acquitter une lecture ou une écriture pour qu'elle soit validée (`ONE` = 1 nœud, `QUORUM` = $\lfloor 3/2 \rfloor + 1 = 2$ nœuds, `ALL` = 3 nœuds).

### Résultats des 5 scénarios obligatoires exécutés sur le cluster

| Scénario | État des nœuds (`nodetool status`) | Niveau testé | Résultat obtenu | Interprétation |
| :--- | :--- | :--- | :--- | :--- |
| **1. Cluster sain** | 3 nœuds `UN` (`172.18.0.5`, `.7`, `.9`) | `ONE`, `QUORUM`, `ALL` | **Succès** sur les 3 niveaux (3 écritures et lectures validées). | Les 3 réplicas sont joignables : même la cohérence stricte `ALL` répond sans erreur. |
| **2. Un nœud arrêté** (`mobility-cassandra-3` stoppé) | 2 nœuds `UN`, 1 nœud `DN` | `ONE`, `QUORUM` | **Succès** (`count = 3` en `ONE`, écriture + `count = 4` en `QUORUM`). | `ONE` (1/3) et `QUORUM` (2/3) tolèrent la perte d'un nœud sur `RF=3`. |
| **2 bis. Un nœud arrêté** | 2 nœuds `UN`, 1 nœud `DN` | `ALL` | **Échec attendu** : `UnavailableException (required_replicas: 3, alive_replicas: 2)`. | `ALL` exige les 3 réplicas actifs et sacrifie la disponibilité dès la première panne. |
| **4. Deux nœuds arrêtés** (`cassandra-2` et `3` stoppés) | 1 nœud `UN`, 2 nœuds `DN` | `ONE` | **Succès** (écriture + `count = 5` validés sur le seul nœud survivant). | `ONE` assure une disponibilité maximale tant qu'au moins 1 réplica reste en ligne. |
| **4 bis. Deux nœuds arrêtés** | 1 nœud `UN`, 2 nœuds `DN` | `QUORUM` (et `ALL`) | **Échec attendu** : `UnavailableException (required_replicas: 2, alive_replicas: 1)`. | Le quorum (2 nœuds requis) ne peut plus être atteint avec un seul nœud actif. |
| **3 & 5. Retour des nœuds et convergence** | 3 nœuds revenus `UN` | `QUORUM` sur `cassandra-3` | **Succès** : les 5 lignes (`5000` à `5004`, y compris celles écrites pendant les pannes) sont restituées. | Grâce aux *hinted handoffs* et au mécanisme de réparation à la lecture (*read repair*), les nœuds redémarrés ont rattrapé leur retard et convergé. |

---

## 8. Supervision Technique (Prometheus & Grafana)

* **Différence avec le dashboard métier :** le dashboard **Streamlit** s'adresse aux équipes d'exploitation mobilité (état des batteries, localisation des vélos à Paris, météo), tandis que **Prometheus et Grafana** supervisent la santé de l'infrastructure technique (disponibilité des services `up`, latence HTTP, consommation CPU/mémoire des conteneurs et état des bases de données).
* **Indicateurs surveillés :** disponibilité de l'API FastAPI (`/metrics`), taux d'erreurs HTTP, ressources système des conteneurs Docker et alertes en cas d'indisponibilité d'un service ou d'un nœud Cassandra.