# Présentation détaillée de mon expérience à la Société Générale

## 1. Contexte général du stage

J'ai effectué un stage en tant que **Data Analyst à la Société Générale, d'avril à août 2024**.

L'objectif général de mon travail était d'exploiter des données afin de réaliser des analyses et de préparer des jeux de données pouvant ensuite être utilisés pour des études statistiques et des travaux de Machine Learning.

Le travail commençait principalement par la récupération des données dans une base de données PostgreSQL. Il fallait ensuite comprendre leur structure, effectuer des requêtes SQL pour extraire les informations utiles, préparer les données avec Python et réaliser différentes analyses.

L'idée était de passer de données brutes, parfois volumineuses, à des données suffisamment propres et structurées pour pouvoir les exploiter correctement.

## 2. Organisation du travail et déroulement du projet

Mon travail pouvait être organisé en plusieurs grandes étapes.

### Étape 1 : Compréhension des données et de leur structure

Avant de commencer les analyses, il fallait comprendre les données disponibles.

Je travaillais notamment avec PostgreSQL, qui permettait d'interroger les bases de données utilisées dans le cadre du projet.

La première chose consistait à identifier les tables disponibles, comprendre les informations qu'elles contenaient et déterminer comment elles étaient organisées.

Par exemple, dans un environnement bancaire, on peut retrouver des tables contenant des informations sur les clients, les produits, les opérations ou encore les historiques d'activité.

Voici un exemple fictif de structure de base de données :

- `clients` : informations générales sur les clients.
- `operations` : historique des opérations.
- `comptes` : informations relatives aux comptes.
- `produits` : informations sur les produits bancaires.
- `historique_activite` : historique de certaines activités.

Ces noms sont des exemples pédagogiques et ne correspondent pas nécessairement aux tables que j'ai utilisées.

Il fallait également comprendre les relations entre les tables, les identifiants permettant de les relier et la signification des différentes colonnes.

### Étape 2 : Extraction des données avec SQL et PostgreSQL

Une fois les données comprises, je passais à leur extraction.

J'utilisais SQL pour interroger PostgreSQL et récupérer uniquement les informations nécessaires aux analyses.

Par exemple, une requête pouvait permettre de récupérer certaines informations sur une période donnée, de filtrer des enregistrements ou de regrouper des données selon un critère.

Exemple fictif :

```sql
SELECT
    client_id,
    COUNT(*) AS nombre_operations,
    SUM(montant) AS montant_total
FROM operations
WHERE date_operation >= '2024-01-01'
GROUP BY client_id;
```

Cette requête permettrait, dans un contexte bancaire fictif, de calculer le nombre d'opérations et le montant total associé à chaque client sur une période donnée.

Je pouvais également utiliser des jointures pour rapprocher plusieurs tables.

```sql
SELECT
    c.client_id,
    c.categorie,
    o.date_operation,
    o.montant
FROM clients c
INNER JOIN operations o
    ON c.client_id = o.client_id;
```

L'objectif était de constituer des extractions cohérentes et exploitables pour la suite du travail.

**Pourquoi SQL était important ?**

Parce que les données pouvaient être volumineuses. Il était donc préférable d'effectuer une partie du filtrage, des jointures et des agrégations directement dans PostgreSQL plutôt que de récupérer inutilement toutes les données dans Python.

### Étape 3 : Préparation et nettoyage des données avec Python

Après l'extraction, je travaillais sur les données avec Python, notamment avec Pandas.

L'objectif était de vérifier leur qualité et de les préparer avant les analyses.

Les opérations pouvaient notamment concerner :

- La détection des valeurs manquantes.
- La recherche de doublons.
- La vérification des types de données.
- La détection de valeurs incohérentes.
- La transformation de certaines variables.
- La préparation des colonnes nécessaires aux analyses.

Exemple fictif avec Pandas :

```python
import pandas as pd

df = pd.read_csv("donnees_extraites.csv")

# Vérifier la structure du jeu de données
print(df.info())

# Identifier les valeurs manquantes
print(df.isnull().sum())

# Identifier les doublons
print(df.duplicated().sum())

# Supprimer les doublons
df = df.drop_duplicates()

# Convertir une colonne en date
df["date_operation"] = pd.to_datetime(
    df["date_operation"],
    errors="coerce"
)
```

Le travail ne consistait donc pas simplement à récupérer les données. Il fallait aussi s'assurer qu'elles étaient suffisamment fiables pour éviter de fausser les résultats des analyses.

### Étape 4 : Constitution des jeux de données

Après l'extraction et le nettoyage, je préparais des jeux de données adaptés aux besoins des analyses.

Un jeu de données devait contenir les bonnes variables, être correctement structuré et présenter un niveau de qualité suffisant.

Par exemple, dans un scénario bancaire fictif, on pourrait avoir un fichier contenant :

| client_id | anciennete | nombre_operations | montant_total |
|---|---:|---:|---:|
| 1001 | 5 | 24 | 3500 |
| 1002 | 2 | 12 | 1800 |
| 1003 | 8 | 37 | 6200 |

Ces données illustrent simplement la manière dont un jeu de données peut être structuré. Elles ne représentent pas les données réelles de mon stage.

Cette étape était importante parce que la qualité du jeu de données influence directement la pertinence des analyses statistiques et des modèles de Machine Learning.

### Étape 5 : Analyses statistiques avec Python

Une fois les données préparées, je réalisais des analyses statistiques pour mieux comprendre leur comportement.

L'objectif était notamment d'étudier les distributions, les tendances et les relations entre différentes variables.

Je pouvais utiliser des bibliothèques comme Pandas et les outils statistiques de Python.

Quelques exemples d'analyses :

- Calcul de moyennes et de médianes.
- Étude des minimums et maximums.
- Analyse de la dispersion des données.
- Étude des corrélations entre variables.
- Identification de valeurs atypiques.
- Comparaison de différentes catégories.

Exemple :

```python
# Statistiques descriptives
print(df.describe())

# Calcul des corrélations entre variables numériques
print(df.corr(numeric_only=True))
```

Ces analyses permettaient de mieux comprendre les données avant d'aller plus loin dans la modélisation.

### Étape 6 : Comparaison de modèles de Machine Learning

J'ai également travaillé sur des modèles de Machine Learning en Python.

L'objectif était d'étudier et de comparer différents modèles afin d'évaluer leur capacité à répondre au problème de modélisation étudié.

Le travail consistait à préparer les données, sélectionner les variables utiles, séparer les données d'entraînement et de test, entraîner les modèles et comparer leurs résultats.

Dans un exemple de problème de régression, on pourrait comparer :

- La régression linéaire.
- Un modèle Random Forest Regressor.
- Un modèle de Gradient Boosting.

Ces algorithmes sont des exemples de modèles possibles, pas une liste confirmée des modèles que j'ai utilisés pendant le stage.

Pour une tâche de classification, les modèles et les métriques seraient différents.

Dans un problème de régression, on pourrait notamment comparer les modèles à l'aide de métriques comme :

- MAE : erreur absolue moyenne.
- MSE : erreur quadratique moyenne.
- RMSE : racine de l'erreur quadratique moyenne.
- R² : coefficient de détermination.

L'objectif était de ne pas se limiter à entraîner un modèle, mais de comprendre ses performances et de comparer les résultats obtenus.

## 3. Les difficultés rencontrées et les solutions apportées

### Difficulté 1 : Travailler avec des volumes importants de données

Une première difficulté pouvait être liée au volume des données.

Lorsqu'on travaille avec une base de données contenant un grand nombre d'enregistrements, récupérer toutes les données directement dans Python peut devenir coûteux en mémoire et ralentir les traitements.

**Solution :**

Je privilégiais les requêtes SQL pour effectuer une première sélection directement dans PostgreSQL.

Par exemple :
- Filtrer les données selon une période.
- Sélectionner uniquement les colonnes utiles.
- Effectuer certaines agrégations directement dans la base.
- Éviter de récupérer des informations qui ne seraient pas utilisées.

Cela permettait de réduire le volume de données transférées vers Python.

### Difficulté 2 : Les valeurs manquantes

Une autre difficulté rencontrée dans les travaux de préparation des données concerne les valeurs manquantes.

Par exemple, certaines lignes peuvent ne pas contenir de valeur pour une variable particulière.

Cela peut poser problème lorsqu'on réalise des analyses statistiques ou qu'on entraîne un modèle de Machine Learning.

**Solution :**

Je devais d'abord identifier les colonnes concernées et mesurer l'importance des valeurs manquantes.

Ensuite, le traitement dépendait de la nature de la variable et du contexte :

- Supprimer certaines lignes lorsque cela était justifié.
- Remplacer certaines valeurs par une moyenne ou une médiane lorsque cette méthode était pertinente.
- Conserver une catégorie spécifique pour certaines variables.
- Signaler les données trop incomplètes.

Il ne fallait surtout pas remplacer systématiquement toutes les valeurs manquantes par zéro, car cela pouvait introduire un biais.

### Difficulté 3 : Les doublons dans les données

Les doublons peuvent également fausser les analyses.

Par exemple, si un même enregistrement apparaît plusieurs fois, un calcul statistique peut compter plusieurs fois une information qui ne devrait être prise en compte qu'une seule fois.

**Solution :**

J'utilisais les vérifications disponibles dans Pandas pour identifier les doublons.

Mais avant de les supprimer, il fallait comprendre ce qui définissait réellement un doublon.

Deux lignes ayant le même identifiant client ne sont pas nécessairement des doublons si elles correspondent à deux opérations différentes.

Il fallait donc choisir les bonnes colonnes pour effectuer la vérification.

### Difficulté 4 : Les incohérences entre les données

Il pouvait également y avoir des incohérences de format ou de type.

Par exemple :
- Une date enregistrée sous forme de texte.
- Un montant enregistré sous forme de chaîne de caractères.
- Des catégories écrites différemment.
- Des valeurs qui ne respectent pas les règles attendues.

**Solution :**

Je procédais à des vérifications avec Pandas, puis je convertissais les colonnes lorsque cela était nécessaire.

Je pouvais également harmoniser certaines valeurs pour faciliter les analyses.

L'objectif était d'avoir un jeu de données cohérent avant de passer à la modélisation.

### Difficulté 5 : Les jointures entre plusieurs tables SQL

Lorsqu'on travaille avec plusieurs tables, il faut comprendre leurs relations pour récupérer les bonnes informations.

Une mauvaise jointure peut provoquer des doublons ou produire des résultats incorrects.

**Solution :**

Je devais identifier les clés permettant de relier les tables et vérifier le résultat des jointures.

Je pouvais notamment comparer le nombre de lignes avant et après une jointure et vérifier que les identifiants étaient cohérents.

Cela permettait de détecter rapidement certaines erreurs.

### Difficulté 6 : Choisir les variables pertinentes pour les analyses

Une difficulté importante en Data Analysis et en Machine Learning est de déterminer quelles variables sont réellement utiles.

Toutes les colonnes d'un jeu de données ne contribuent pas nécessairement à l'analyse.

Certaines variables peuvent être redondantes, peu informatives ou contenir trop de valeurs manquantes.

**Solution :**

Je commençais par analyser les variables disponibles et leurs distributions.

Je pouvais ensuite étudier les corrélations entre certaines variables et leur intérêt pour le problème étudié.

L'objectif était de construire un jeu de données plus pertinent pour les analyses et la modélisation.

### Difficulté 7 : Comparer correctement les modèles de Machine Learning

Un autre point délicat était la comparaison des modèles.

Un modèle peut obtenir de bons résultats sur les données d'entraînement, mais être moins performant sur de nouvelles données.

Il ne suffit donc pas de regarder les résultats de l'entraînement pour conclure qu'un modèle est bon.

**Solution :**

Je devais comparer les modèles sur une base d'évaluation cohérente, en utilisant notamment une séparation entre les données d'entraînement et de test.

Pour un problème de régression, on pouvait comparer les erreurs avec le MAE, le RMSE ou encore le R².

L'objectif était d'identifier le modèle qui généralisait le mieux, et pas simplement celui qui apprenait le mieux les données d'entraînement.

### Difficulté 8 : Éviter les fuites de données (data leakage)

En Machine Learning, une fuite de données peut se produire lorsqu'une information provenant indirectement des données de test est utilisée pendant l'entraînement.

Cela peut donner des performances artificiellement élevées.

**Solution :**

Il fallait respecter la séparation entre les données d'entraînement et les données de test.

Les transformations qui apprennent des paramètres à partir des données, comme l'imputation ou la normalisation, doivent être ajustées uniquement sur les données d'entraînement, puis appliquées aux données de test.

Cette précaution permet d'obtenir une évaluation plus réaliste.

## 4. Organisation technique du travail

Mon travail reposait principalement sur deux environnements :

**PostgreSQL :**
- Exploration des tables.
- Requêtes SQL.
- Filtrage des données.
- Jointures.
- Agrégations.
- Extraction des jeux de données.

**Python :**
- Manipulation des données avec Pandas.
- Nettoyage et préparation.
- Analyses statistiques.
- Comparaison de modèles de Machine Learning.

Le déroulement général était donc le suivant :

1. Comprendre les données disponibles.
2. Interroger la base PostgreSQL.
3. Extraire les informations utiles.
4. Préparer les données avec Python.
5. Réaliser les analyses statistiques.
6. Préparer les données pour la modélisation.
7. Entraîner et comparer les modèles.
8. Analyser les résultats.

## 5. Comment présenter cette expérience à l'oral

« Lors de mon stage à la Société Générale, j'ai travaillé comme Data Analyst pendant quatre mois, d'avril à août 2024.

Mon travail consistait principalement à exploiter des données à partir de bases PostgreSQL pour les préparer et les rendre exploitables dans le cadre d'analyses statistiques et de travaux de Machine Learning.

Concrètement, je commençais par interroger les bases de données avec SQL. Je réalisais des requêtes pour extraire les informations nécessaires, faire des jointures entre plusieurs tables et constituer des jeux de données.

Ensuite, je passais sur Python, notamment avec Pandas, pour effectuer le nettoyage et la préparation des données. Je vérifiais par exemple les valeurs manquantes, les doublons, les types de données et certaines incohérences.

Une fois les données préparées, je réalisais des analyses statistiques pour mieux comprendre les variables et leur comportement.

J'ai également travaillé sur la partie Machine Learning, avec la préparation des données, l'entraînement et la comparaison de modèles afin d'évaluer leurs performances.

L'une des difficultés importantes dans ce type de travail était de garantir la qualité des données avant les analyses et la modélisation. Une autre difficulté était de travailler efficacement avec des volumes importants, ce qui nécessitait notamment d'optimiser les requêtes SQL et de limiter les données récupérées dans Python.

Cette expérience m'a permis de mieux comprendre toute la chaîne de traitement de la donnée, depuis son extraction dans une base de données jusqu'à son exploitation dans des analyses et des modèles de Machine Learning. »

## 6. Questions possibles du recruteur

**Pourquoi utilisiez-vous PostgreSQL et Python ?**

PostgreSQL me permettait d'interroger les bases de données et d'extraire les informations nécessaires. Python me permettait ensuite de manipuler les données, de les nettoyer, de réaliser des analyses statistiques et de travailler sur les modèles de Machine Learning.

**Pourquoi ne pas tout faire directement avec Python ?**

Lorsque les données sont volumineuses, il est plus efficace d'effectuer les premières opérations de filtrage et d'agrégation directement dans la base de données. Cela évite de transférer inutilement de grandes quantités de données vers Python.

**Comment vérifiez-vous la qualité d'un jeu de données ?**

Je vérifie notamment les valeurs manquantes, les doublons, les types de données, les incohérences et les valeurs atypiques. Je regarde également si les données sont adaptées à l'analyse que je souhaite réaliser.

**Comment choisissez-vous un modèle de Machine Learning ?**

Je commence par comprendre le problème à résoudre et la nature de la variable cible. Ensuite, je sélectionne des modèles adaptés, je les entraîne et je compare leurs performances sur des données de test à l'aide de métriques pertinentes.

**Quelle est la différence entre Data Analysis et Machine Learning ?**

La Data Analysis consiste à explorer et comprendre les données pour en tirer des informations. Le Machine Learning va plus loin en permettant notamment de construire des modèles capables d'apprendre des relations à partir des données et de réaliser des prédictions ou des classifications.

**Qu'est-ce que cette expérience vous a apporté ?**

Elle m'a permis de développer mes compétences en SQL, PostgreSQL et Python, mais surtout de comprendre l'importance de la qualité des données. J'ai également pu découvrir plus concrètement le processus de préparation, d'analyse et de modélisation des données en entreprise.
