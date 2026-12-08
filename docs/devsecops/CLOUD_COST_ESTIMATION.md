# Estimation de coût cloud
Cette estimation est une grille de décision, pas un devis ni une autorisation de
dépense. Les prix Azure varient selon région, modèle de facturation, quotas,
crédits étudiants, taxes, stockage et trafic ; vérifier le calculateur Azure au
moment de l’activation.
| Poste | Staging VM Compose | Option production managée | Risque |
|---|---|---|---|
| VM Linux | obligatoire, taille basse à moyenne | plusieurs instances éventuelles | quota, burst et crédit |
| Disque OS + données | obligatoire | par instance/service | IOPS et snapshots |
| IP/DNS/TLS | IP standard + DNS | DNS/TLS managés possibles | trafic et renouvellement |
| PostgreSQL | dans la VM, coût faible | service managé, coût supérieur | sauvegardes/HA |
| Monitoring | logs/metrics locaux | Azure Monitor ou équivalent | rétention et ingestion |
| Backup externe | recommandé | stockage redondant | egress/rétention |
La recommandation est de commencer avec une VM de staging et un budget plafond
mensuel défini par le propriétaire, puis de migrer PostgreSQL vers un service
managé seulement après mesure du trafic et des exigences RPO/RTO. Aucun service
n’est provisionné et aucune carte bancaire n’est demandée par cette phase.
