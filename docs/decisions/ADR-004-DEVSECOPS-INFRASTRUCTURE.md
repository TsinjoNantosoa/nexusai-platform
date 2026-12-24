# ADR-004 — Infrastructure DevSecOps progressive
## Décision
Conserver Docker Compose comme chemin de staging supporté, préparer une
architecture Azure VM simple, ajouter des contrôles CI/SAST/supply-chain et
maintenir Kubernetes comme laboratoire optionnel.
## Raisons

Le produit est un monolithe modulaire ; introduire Kubernetes ou des services
distribués obligatoires avant d’avoir un besoin mesuré augmenterait le coût et
la surface opérationnelle. Les contrôles de provenance, d’images, de secrets,
de backup et de rollback apportent une valeur immédiate sans modifier les
règles financières.

## Conséquences

Les workflows de publication, Terraform et Ansible nécessitent encore une
activation propriétaire et des validations distantes. Les objectifs SLO,
RPO/RTO et le choix PostgreSQL managé doivent être recalibrés avec du trafic
mesuré avant une mise en production.
