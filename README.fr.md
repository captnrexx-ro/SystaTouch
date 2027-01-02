# SystaTouch pour Home Assistant

[Deutsch](README.md) · [English](README.en.md) · [Italiano](README.it.md) · [Nederlands](README.nl.md) · [Polski](README.pl.md) · **Français** · [Español](README.es.md)

SystaTouch communique avec le régulateur Paradigma Compact C sur le réseau local. Il propose un écran virtuel et une arborescence des menus, sans serveur supplémentaire ni compte en ligne.

**Compatibilité de la version 0.10.1** · Les essais ont été réalisés sur un Compact C 2.20 **avec l’écran en allemand**. L’intégration identifie les pages à partir des libellés allemands. Home Assistant peut être en anglais. La configuration s’arrête avant tout accès à l’écran si elle détecte un SystaComfort II ou un régulateur inconnu. La détection du SystaComfort II a seulement été simulée. Vous pouvez [signaler votre modèle](https://github.com/captnrexx-ro/SystaTouch/issues/new?template=regler.md) en joignant les données anonymes de la configuration.

## Fonctions disponibles

- Suivez la pression, les températures de départ et de retour, les heures de marche et les démarrages de la chaudière. Consultez le circuit de chauffage, la température extérieure, l’eau chaude sanitaire, le bouclage et l’état du système.
- Parcourez l’écran virtuel et consultez à la demande les trois programmes de chauffage ainsi que les horaires d’eau chaude et de bouclage. Seul l’état de la carte SD est accessible.
- En mode installateur, consultez onze paramètres supplémentaires et lancez un diagnostic de la chaudière. La demande instantanée ne permet pas de déduire la durée de marche du brûleur. Chaque relevé libère l’écran. Le suivant demande une nouvelle authentification avec le code enregistré. Le rôle de commande principale reste actif jusqu’à la fermeture du diagnostic ou après 60 minutes d’inactivité.

## En préparation

- **0.11.0 et 0.12.0 · Essais sur site** — Détection des défauts de sonde et de chaudière, notifications facultatives, contrôle déclenché par un changement du code Modbus et commande du circulateur en pourcentage. Comparaison avant et après entretien, trois rapports imprimables et export JSON/CSV. Les rapports et les conseils pour la Modula NT sont en allemand.
- **0.13.0 · Prototype** — Lecture des mesures par UDP 7260 en laissant l’écran disponible.
- **0.14.0 et 0.15.0 · À l’étude** — Contrôle de cohérence des mesures, synchronisation facultative de l’horloge et comparaison des libellés en plusieurs langues.

## Utilisation avec Modbus

Pour les relevés fréquents, nous recommandons [l’intégration Paradigma de nussfuellung](https://github.com/nussfuellung/paradigma-homeassistant). Modbus TCP laisse l’écran libre. Lors de nos essais, Modbus a enregistré deux cycles de charge du ballon de 11 et 12 minutes ainsi que la marche résiduelle de la pompe entre deux relevés complets de SystaTouch espacés de six heures. Utilisez SystaTouch pour l’écran, les horaires et le suivi de la pression et de la courbe de chauffe. Choisissez une seule source par mesure pour les statistiques à long terme.

## Installation

1. Effectuez une sauvegarde. Cherchez **SystaTouch** dans HACS. Si nécessaire, ajoutez `https://github.com/captnrexx-ro/SystaTouch` comme dépôt personnalisé de type **Integration**. Pour une installation manuelle, copiez le dossier `custom_components/systatouch` de l’archive ZIP dans `/config/custom_components/systatouch`.
2. Redémarrez Home Assistant Core. Dans **Paramètres → Appareils et services → Ajouter une intégration**, sélectionnez SystaTouch et indiquez l’adresse IPv4 locale du régulateur. Autorisez le trafic UDP local sur le port 8001 et sur le port S-Touch annoncé par le régulateur.
3. Vérifiez les premiers relevés. Les valeurs restaurées portent l’attribut `systatouch_restored` jusqu’à leur actualisation. Si l’écran est occupé, réessayez plus tard. Il faut un compte administrateur pour l’écran virtuel. Vous pouvez importer [dashboard.yaml](dashboard.yaml) dans un tableau de bord vide et adapter les identifiants des entités.

## Accès et confidentialité

La modification des paramètres de chauffage est expérimentale. Elle requiert l’accès installateur et une confirmation pour chaque modification. Un avertissement apparaît pour les versions non vérifiées. Lisez le [guide en allemand](ANLEITUNG.md) et vérifiez chaque réglage sur le régulateur. Le code est conservé localement en clair et peut figurer dans les sauvegardes. Pour le solaire thermique, les chaudières à granulés ou d’autres menus, vous pouvez [signaler une page](https://github.com/captnrexx-ro/SystaTouch/issues/new?template=menue.md). Vérifiez les [données de diagnostic](DIAGNOSE.md). Ne publiez ni données personnelles, ni codes, ni sauvegardes.

Projet indépendant de Paradigma. Une partie de la communication avec l’écran repose sur [SystaPi 3.1](https://github.com/beep-projects/SystaPi/tree/3.1), © 2025 The beep-projects contributors. [GPL-3.0-or-later](LICENSE).
