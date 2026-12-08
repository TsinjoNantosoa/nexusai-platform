# Architecture cloud proposée
## Choix initial
Pour un staging à faible trafic, l’option la plus simple est une VM Linux Azure
unique avec Docker Compose, disque de données séparé, NSG restrictif, DNS/TLS en
amont et sauvegardes PostgreSQL hors VM. Cette option limite les coûts et la
complexité opérationnelle. PostgreSQL managé devient préférable avant une
production avec exigences de disponibilité, sauvegarde et maintenance fortes.
## Confiance et flux

Internet → DNS/TLS/reverse proxy → frontend Nginx → backend interne → PostgreSQL
privé. Les workers AI/Stripe et les migrations restent des processus séparés.
PostgreSQL n’a aucun port public. Les secrets viennent d’un gestionnaire de
secrets ou d’un fichier de déploiement protégé, jamais d’une image ou du bundle
frontend.

## Identité

La future CI Azure doit préférer OIDC fédéré à une clé client longue durée. Les
permissions de la managed identity doivent être limitées au resource group et
aux opérations nécessaires. Aucun abonnement, tenant ou crédit étudiant n’est
présumé actif.

## Décision

Compose est le chemin supporté pour le premier staging. Kubernetes est un
laboratoire optionnel documenté séparément et ne devient pas une dépendance de
production sans besoin mesuré.
