"""Bounded investigation and conservative reconciliation of photographic scales.

Only public, generic metadata can enter the documentary lookup. Image clues
and document claims never share an observation channel. Missing information
is not negative evidence; reference ranges are not owner measurements.
"""

from collections import deque
from dataclasses import asdict, dataclass
from math import isfinite
from statistics import median

from .photo_investigation import CUE_GATES, CueGate, Interval


@dataclass(frozen=True)
class Reference:
    id: str
    authority: str
    url: str
    families: tuple[str, ...]
    purpose: str
    limitation: str
    region: str = "FR"


REFERENCES = (
    Reference("enedis-supports", "Enedis", "https://www.enedis.fr/media/4053/download#page=27",
              ("utility_pole",), "Types bois/béton, classes d'appui, implantation et hauteur.",
              "Un trait à 4 m du pied physique ne signifie pas 4 m au-dessus du terrain."),
    Reference("cerema-curbs", "Cerema", "https://app-nc.cerema.fr/accessibilite_standard_cnig_profils_usagers/",
              ("curb", "terrain"), "Bordures abaissées, dévers et différences de niveaux.",
              "Guide de reconnaissance : le profil posé et sa hauteur apparente restent à établir."),
    Reference("aqc-base", "Agence Qualité Construction", "https://qualiteconstruction.com/ressource/fiches-pathologie-batiment/remontees-capillaires/",
              ("paint_band",), "Soubassement et liaison de l'enduit au terrain.",
              "Une limite de couleur n'indique ni un diagnostic d'humidité ni une cote de niveau."),
    Reference("wibaie-openings", "WIBAIE", "https://www.wibaie.fr/nos-conseils/dimensions-standard-des-baies-et-fenetres",
              ("opening", "neighbor"), "Dimensions courantes, ouvrants et sur-mesure.",
              "Le dormant, le tableau et l'ouvrant sont des bords différents."),
    Reference("prefal-openings", "Préfal", "https://www.prefal.fr/quelle-est-la-dimension-dune-fenetre-standard/",
              ("opening", "neighbor"), "Dimensions courantes et distinguer ouvertures diverses.",
              "Deux catalogues de fenêtres ne font pas deux familles d'échelle indépendantes."),
    Reference("vmzinc-gutters", "VMZINC", "https://www.vmzinc.com/fr-fr/evacuations-d-eaux-pluviales/gamme-de-gouttieres-vmzinc",
              ("gutter",), "Variantes demi-rondes, régionales et profils ou développés usuels.",
              "Le développé de la tôle n'est pas le diamètre apparent en photo."),
    Reference("fcba-deck", "FCBA", "https://www.fcba.fr/ressources/guide-de-conception-et-de-realisation-des-terrasses-en-bois/",
              ("construction", "terrace"), "Platelage, ossature et alternatives de mise en œuvre.",
              "Un exemple de structure ne prouve ni le matériau ni la section d'une pièce."),
    Reference("housing-stairs", "Légifrance", "https://www.legifrance.gouv.fr/loda/id/JORFTEXT000031692481",
              ("stair",), "Vocabulaire des girons et contremarches; dispositions d'accessibilité.",
              "Prescription de portée limitée, pas cote constatée ni distribution statistique."),
    Reference("aqc-roof-penetrations", "Agence Qualité Construction",
              "https://qualiteconstruction.com/ressource/fiches-pathologie-batiment/infiltrations-couvertures-tuile/",
              ("chimney",), "Reconnaître les pénétrations de couverture et leurs raccords au versant.",
              "Un contact de silhouette ne prouve ni le versant porteur, ni l'usage, ni l'étanchéité."),
    Reference("poujoulat-roof-outlets", "Cheminées Poujoulat",
              "https://www.poujoulat.fr/fr/nos-solutions/maison-individuelle/creer/sorties-de-toit",
              ("chimney",), "Alternatives de coiffe, souche et sortie de ventilation.",
              "Une forme ressemblante ne suffit pas à reconnaître un modèle ou une cote extérieure."),
    Reference("fabemi-concrete-blocks", "Fabemi", "https://www.fabemi.fr/produit/bloc-coffrage-beton-15-20/",
              ("masonry",), "Axes des dimensions et variantes d'une famille de blocs de coffrage.",
              "Un motif peint, un joint d'enduit ou un mur en pierre n'identifie aucun module de catalogue."),
)


def lookup_references(family):
    """Select reviewed public references offline, without any house metadata."""
    return tuple(ref for ref in REFERENCES if family in ref.families)


# Sections 8.3.1.3–8.3.1.7: typical implantation formulas; the guide
# specifically requires inspection for over-implantation. This is a set of
# alternative, document-backed hypotheses, not a population confidence range.
_POLE_PROFILES = {
    "wood_or_light_concrete_alignment": (.90, .50),
    "wood_or_light_concrete_terminal": (.90, .70),
    "heavy_concrete_alignment": (.95, 1.30),
    "heavy_concrete_terminal": (.95, 1.50),
    "telecom": (.90, .70),
}


def pole_exposure_hypotheses(nominal_height_m, *, identified_profile=None, extra_embedment_m=None):
    """Expand a documented nominal support length into competing local hypotheses.

    A nominal input is not guessed from its image height. If embedding is
    unknown, return the typical above-ground value only as a hypothesis. This
    cannot establish an installed height without independent field/photo
    support, a visible ground contact, and a depth transfer to the building.
    """
    if not isfinite(nominal_height_m) or nominal_height_m <= 0:
        raise ValueError("Expected a positive nominal pole length")
    if extra_embedment_m is not None and (not isfinite(extra_embedment_m) or extra_embedment_m < 0):
        raise ValueError("Additional embedment must be nonnegative")
    if identified_profile is not None and identified_profile not in _POLE_PROFILES:
        raise ValueError("Unknown pole profile")
    candidates = []
    for profile, (ratio, offset) in _POLE_PROFILES.items():
        if identified_profile is not None and profile != identified_profile:
            continue
        typical = ratio * nominal_height_m - offset
        conditional = typical - (extra_embedment_m or 0)
        if conditional > 0:
            candidates.append({"profile": profile, "nominal_m": nominal_height_m, "typical_above_ground_m": round(typical, 4),
                               "conditional_above_ground_m": round(conditional, 4) if extra_embedment_m is not None else None,
                               "status": "documentary_hypothesis", "source": "enedis-supports"})
    return candidates


@dataclass(frozen=True)
class Lead:
    question: str
    yes: tuple[str, ...] = ()
    no: tuple[str, ...] = ()
    unknown: tuple[str, ...] = ()


# A new clue opens specific investigations, including in other photo families.
# The same lead can be reached by several routes but inspected once per run.
LEADS = {
    "utility_pole.vertical_candidate": Lead("La verticale porte-t-elle câbles, isolateurs ou armement, plutôt que luminaire ou simple piquet ?",
                                            ("utility_pole.paired_shaft_edges", "utility_pole.support_type", "utility_pole.foot_visible", "utility_pole.top_visible")),
    "utility_pole.paired_shaft_edges": Lead("Deux bords décrivent-ils le même fût ou deux objets verticaux différents ?",
                                           ("utility_pole.repeated_internal_contrast",)),
    "utility_pole.repeated_internal_contrast": Lead("Un motif interne persiste-t-il hors de la zone d’ajustement, contrairement aux bandes voisines ?",
                                                    ("utility_pole.support_type",)),
    "utility_pole.support_type": Lead("Béton, bois ou métal : profil, perforations, rétrécissement et marquage distinguent-ils la classe ?",
                                      ("utility_pole.height_above_grade_or_certified_mark",)),
    "utility_pole.foot_visible": Lead("Le pied réel touche-t-il le sol, ou le support se poursuit-il derrière un obstacle ?",
                                      ("terrain.pole_ground_contact",)),
    "utility_pole.top_visible": Lead("La tête entière est-elle visible, distincte du premier câble ou du bord de l'image ?",
                                      ("utility_pole.height_above_grade_or_certified_mark",)),
    "utility_pole.height_above_grade_or_certified_mark": Lead("Peut-on distinguer hauteur incorporée au terrain et hauteur utile ou identifier un repère de longueur certifiée ?",
                                                               ("utility_pole.metric_depth_relation",)),
    "utility_pole.metric_depth_relation": Lead("Le même pied est-il retrouvé en deux vues et localisé en profondeur par rapport au mur ?"),
    "curb.parallel_edges": Lead("Les segments correspondent-ils au fil d'eau et à l'arête haute de la même bordure ?",
                                ("curb.curb_profile", "curb.both_ends_visible", "terrain.street_wall_tie")),
    "curb.curb_profile": Lead("Profil haut continu, abaissé, transition ou simple raccord d'enrobé ?",
                              ("curb.installed_dimension_compatible",)),
    "curb.both_ends_visible": Lead("Voit-on les deux bords de la section verticale au même endroit et non des bords à profondeurs différentes ?",
                                   ("curb.same_metric_plane",)),
    "curb.installed_dimension_compatible": Lead("Une référence porte-t-elle sur la hauteur installée visible et non la hauteur totale de la pièce ?"),
    "curb.same_metric_plane": Lead("Existe-t-il un chemin métrique indépendant reliant la bordure au bâtiment ?"),
    "paint_band.color_edge": Lead("La limite colorée persiste-t-elle dans l'autre vue, sans se déplacer comme une ombre ?",
                                  ("paint_band.persistent_material_boundary", "paint_band.shared_corner")),
    "paint_band.persistent_material_boundary": Lead("Le soubassement montre-t-il une texture ou un changement d'enduit, pas seulement une couleur ?",
                                                    ("paint_band.material_change",)),
    "paint_band.material_change": Lead("La frontière correspond-elle au soubassement construit plutôt qu'à un motif peint indépendant ?"),
    "paint_band.shared_corner": Lead("La même limite arrive-t-elle au coin commun, et à la même hauteur après correction de perspective ?",
                                     ("terrain.street_wall_tie", "paint_band.follows_grade")),
    "paint_band.follows_grade": Lead("Le bord de peinture suit-il le terrain plutôt qu'un niveau horizontal de construction ?"),
    "terrain.foreground_edge": Lead("La limite du sol appartient-elle à la rue, à une dalle ou au terrain qui porte la maison ?",
                                    ("terrain.street_wall_tie",)),
    "terrain.street_wall_tie": Lead("Deux vues relient-elles le même point de trottoir au même pied de façade ?",
                                    ("terrain.ground_break", "terrain.separate_terrace_grade")),
    "terrain.ground_break": Lead("Y a-t-il une rupture de pente ou un soutènement entre la rue et le bâtiment ?",
                                 ("construction.support_contact",)),
    "terrain.separate_terrace_grade": Lead("Les pieds des supports, le seuil et le départ de l'escalier sont-ils sur des niveaux différents ?",
                                           ("stair.continuous_run",)),
    "terrain.pole_ground_contact": Lead("Le pied du poteau et le bord de trottoir sont-ils reliés par une surface visible ?",
                                        ("utility_pole.metric_depth_relation", "terrain.street_wall_tie")),
    "opening.aperture_candidate": Lead("Lit-on un cadre, un seuil, du vitrage, une grille ou une paroi rapportée sur le mur ?",
                                      ("opening.host_identity", "opening.both_ends_visible", "opening.visible_panels")),
    "opening.host_identity": Lead("La même ouverture appartient-elle au même mur dans une autre vue ?",
                                  ("opening.same_metric_plane", "neighbor.host_identity")),
    "opening.both_ends_visible": Lead("Les deux bords relevés correspondent-ils au cadre entier et non à l'ouvrant ou au tableau ?",
                                      ("opening.dimension_type_compatible",)),
    "opening.visible_panels": Lead("Peut-on distinguer les vrais vantaux de barres, reflets ou volets ?",
                                   ("opening.dimension_type_compatible",)),
    "opening.dimension_type_compatible": Lead("La famille de menuiserie et le bord mesuré sont-ils compatibles avec le catalogue ?"),
    "opening.same_metric_plane": Lead("La rectification porte-t-elle sur le plan de façade qui supporte l'ouverture ?"),
    "neighbor.host_identity": Lead("Les éléments répétés appartiennent-ils au bâtiment cible ou à un voisin ?",
                                   ("neighbor.dimension_type_compatible", "neighbor.metric_depth_relation")),
    "neighbor.dimension_type_compatible": Lead("L'objet voisin est-il identifié sans réutiliser un étalon du bâtiment cible ?"),
    "neighbor.metric_depth_relation": Lead("Les deux hôtes sont-ils reliés en profondeur par une géométrie vérifiée ?"),
    "gutter.eave_line": Lead("La ligne suit-elle l'égout ou s'agit-il d'une rive, d'un bandeau ou d'une ombre ?",
                             ("gutter.roof_upright_candidate", "gutter.downpipe_junction", "gutter.section_visible")),
    "gutter.roof_upright_candidate": Lead("La jonction verticale suit-elle une descente d'eau, un angle de façade ou une superposition ?",
                                           ("gutter.downpipe_junction",)),
    "gutter.downpipe_junction": Lead("La descente se raccorde-t-elle à cette ligne en plusieurs vues ?",
                                     ("construction.wall_roof_contact",)),
    "gutter.section_visible": Lead("Le profil de face et sa connexion à la couverture permettent-ils de distinguer gouttière et bandeau ?",
                                    ("gutter.catalogue_model_confirmed", "gutter.section_dimension_compatible")),
    "gutter.catalogue_model_confirmed": Lead("Une signature discriminante confirme-t-elle le modèle, plutôt qu'une simple couleur ?",
                                             ("gutter.metric_plane",)),
    "gutter.section_dimension_compatible": Lead("La cote du catalogue et le segment visible mesurent-ils exactement la même section ?"),
    "gutter.metric_plane": Lead("La section du profil possède-t-elle un transfert de profondeur fiable vers l'enveloppe ?"),
    "construction.linear_edge": Lead("Cette arête découpe-t-elle un garde-corps, une dalle, un mur ou un raccord de finition ?",
                                      ("construction.repeated_pickets_below_edge","construction.raised_platform")),
    "construction.repeated_pickets_below_edge": Lead("Des montants se répètent-ils sous l'arête mais pas au-dessus ? Comparer l'étendue avec celle du mur.",
                                                      ("construction.support_contact","construction.raised_platform")),
    "construction.raised_platform": Lead("Platelage, palier massif ou balcon : quel est l'accès et qu'est-ce qui porte la surface ?",
                                         ("construction.board_repetition", "construction.support_contact", "stair.tread_identity")),
    "construction.board_repetition": Lead("Les joints sont-ils ceux de lames réelles, avec chants visibles, plutôt qu'un simple motif ou des planches de coffrage ?",
                                           ("construction.board_model_confirmed",)),
    "construction.board_model_confirmed": Lead("Un profil exact est-il confirmé et exposé dans un plan métrique ?",
                                                ("construction.board_metric_plane",)),
    "construction.board_metric_plane": Lead("Les entraxes apparents incluent-ils des joints et ont-ils été reliés au platelage sans ambiguïté ?"),
    "construction.support_contact": Lead("Le poteau touche-t-il le sol et la structure, ou les éléments ne s'alignent-ils que dans l'image ?",
                                          ("terrain.separate_terrace_grade",)),
    "construction.wall_roof_contact": Lead("Rive, pignon et égout se raccordent-ils effectivement, sans vide ni recouvrement impossible ?"),
    "stair.tread_identity": Lead("Les lignes sont-elles des nez de marche répétés, plutôt que joints, lattes ou ombres ?",
                                 ("stair.continuous_run",)),
    "stair.continuous_run": Lead("Retrouve-t-on départ, arrivée, orientation et marches continues dans deux vues ?",
                                 ("stair.metric_depth_relation", "stair.dimension_prior_applicable")),
    "stair.dimension_prior_applicable": Lead("Une distribution ou un produit identifié fournit-il une plage applicable, plutôt qu'une limite réglementaire ?"),
    "stair.metric_depth_relation": Lead("Le palier et la volée se rejoignent-ils sur un plan et à un niveau compatibles ?",
                                        ("construction.support_contact",)),
    "opening.missing_render_candidate": Lead("Un rectangle visible dans la photo mais absent du rendu correspond-il au même hôte ?",
       ("opening.frame_depth", "opening.aperture_candidate"),
       unknown=("opening.occlusion_alternative",)),
    "opening.frame_depth": Lead("Tableau, linteau, vitrage ou lumière arrière distinguent-ils une ouverture d'un panneau ?",
       ("opening.host_identity",), no=("opening.occlusion_alternative",), unknown=("opening.occlusion_alternative",)),
    "opening.occlusion_alternative": Lead("Le manque apparent vient-il d'un masque, de l'angle de vue ou d'une surface rapportée ?"),
    "chimney.roof_protrusion": Lead("Une émergence est-elle liée au toit du bâtiment ou à un toit voisin ?",
       ("chimney.host_roof_confirmed", "chimney.shape_signature")),
    "chimney.host_roof_confirmed": Lead("Deux vues associent-elles l'émergence à ce toit, sans superposition avec le voisin ?",
       ("chimney.base_contact",), no=("neighbor.host_identity",), unknown=("neighbor.host_identity",)),
    "chimney.base_contact": Lead("La base coïncide-t-elle avec un versant, le faîtage ou un mur de pignon ?",
       ("construction.wall_roof_contact", "chimney.metric_transfer")),
    "chimney.shape_signature": Lead("Une coiffe, un corps ou une embase visible distingue-t-il une souche d'une ventilation ou d'un équipement ?",
       ("chimney.exact_model",), no=("chimney.silhouette_only",), unknown=("chimney.silhouette_only",)),
    "chimney.exact_model": Lead("La référence exacte et la cote extérieure correspondante sont-elles établies ?",
       ("chimney.visible_catalogue_axis",), no=("chimney.silhouette_only",), unknown=("chimney.silhouette_only",)),
    "chimney.visible_catalogue_axis": Lead("Les bords comparés mesurent-ils le même axe du corps, et non le chapeau ou le conduit intérieur ?",
       ("chimney.metric_transfer",)),
    "chimney.metric_transfer": Lead("Les points sont-ils sur un plan rectifié ou reliés au volume par un calage multi-vues ?"),
    "chimney.silhouette_only": Lead("Peut-on garder uniquement position et silhouette relatives sans attribuer d'usage ni de taille ?"),
    "masonry.solid_volume_candidate": Lead("Contrefort, palier plein, mur de soutènement ou simple parapet : les faces adjacentes sont-elles distinctes ?",
       ("masonry.corner_return", "masonry.module_repetition"), unknown=("masonry.separate_mass_topology",)),
    "masonry.corner_return": Lead("Le retour visible délimite-t-il une masse indépendante plutôt qu'une ligne d'enduit ?",
       ("masonry.separate_mass_topology", "construction.support_contact")),
    "masonry.separate_mass_topology": Lead("Quelles relations au palier, au vide sous-jacent et à la façade restent visibles ?",
       ("terrain.ground_contact_candidate", "stair.route_candidate")),
    "masonry.module_repetition": Lead("Des joints réels et réguliers délimitent-ils des blocs entiers dans une même face ?",
       ("masonry.exact_module", "masonry.plaster_or_stone_alternative"),
       no=("masonry.corner_return",), unknown=("masonry.corner_return",)),
    "masonry.exact_module": Lead("Matériau, produit et orientation de pose sont-ils établis, sans confondre hauteur, largeur et épaisseur ?",
       ("masonry.visible_pitch_compatible",), no=("masonry.plaster_or_stone_alternative",), unknown=("masonry.plaster_or_stone_alternative",)),
    "masonry.visible_pitch_compatible": Lead("Plusieurs modules entiers avec leur joint expliquent-ils la portée mesurée ?",
       ("masonry.metric_transfer",)),
    "masonry.metric_transfer": Lead("Une face rectifiée ou un calage indépendant relie-t-il les modules à la dimension à estimer ?"),
    "masonry.plaster_or_stone_alternative": Lead("Le motif est-il décoratif, ou s'agit-il d'éléments irréguliers ? Garder l'enveloppe sans étalon."),
    "terrain.ground_contact_candidate": Lead("Des pieds d'objets distincts peuvent-ils être comparés au même repère de terrain ?",
       ("terrain.shared_vertical_datum", "terrain.separate_terrace_grade")),
    "terrain.shared_vertical_datum": Lead("Dispose-t-on d'un axe vertical et du même repère dans plusieurs vues ?",
       ("terrain.separate_grade_levels", "terrain.ground_break"),
       unknown=("terrain.relative_order_only",)),
    "terrain.separate_grade_levels": Lead("Les départs de volée, pieds de poteau et seuils sont-ils à des niveaux différents ?"),
    "terrain.relative_order_only": Lead("Peut-on observer une succession de niveaux sans supposer de pente ou de hauteurs ?"),
    "stair.route_candidate": Lead("Reconnaît-on une liaison accessible avec départ, arrivée et changement éventuel de direction ?",
       ("stair.turn_landing", "stair.tread_identity", "stair.lower_ground_contact")),
    "stair.turn_landing": Lead("Le changement de direction s'appuie-t-il sur un palier ou correspond-il à une volée tournante ?",
       ("stair.landing_deck_tie", "stair.route_endpoints")),
    "stair.route_endpoints": Lead("Les deux extrémités et les obstacles restent-ils cohérents dans une vue réservée ?"),
    "stair.landing_deck_tie": Lead("Le palier rejoint-il un seuil ou le platelage sans ressaut supposé ni vide ?",
       ("terrace.threshold_contact",)),
    "stair.lower_ground_contact": Lead("Le départ touche-t-il le même plan de sol que le voisinage visible ?",
       ("terrain.ground_contact_candidate",)),
    "terrace.platform_candidate": Lead("Le plateau visible est-il un platelage, un balcon en dalle, un palier ou seulement un garde-corps ?",
       ("terrace.surface_outline", "terrace.support_dependency", "terrace.rail_only_candidate")),
    "terrace.surface_outline": Lead("Les limites du platelage ou de la dalle, distinctes de la lisse, sont-elles visibles ?",
       ("terrace.depth_edges", "terrace.width_edges", "terrace.threshold_contact"),
       no=("terrace.fascia_only",), unknown=("terrace.fascia_only",)),
    "terrace.depth_edges": Lead("Les deux bords homologues perpendiculaires au mur sont-ils identifiés dans le plan du plateau ?",
       ("terrace.depth_transfer",), no=("terrace.support_dependency",), unknown=("terrace.depth_viewpoint_alternative",)),
    "terrace.width_edges": Lead("Les deux extrémités parallèles au mur appartiennent-elles au plateau et non à la lisse ?",
       ("terrace.width_transfer",)),
    "terrace.depth_transfer": Lead("Un calage rectifie-t-il le plan horizontal ou triangule-t-il le débord sans étalon de lisse ?",
       ("terrace.confirmed_ruler",)),
    "terrace.width_transfer": Lead("Le transfert dans le plan porteur conserve-t-il la largeur, distincte du débord ?"),
    "terrace.threshold_contact": Lead("Le plan porteur rejoint-il le seuil ou le palier, et à quel niveau relatif ?",
       ("terrain.separate_terrace_grade", "terrace.height_transfer")),
    "terrace.height_transfer": Lead("Établit-on un repère vertical reliant le vrai sol au niveau du plancher, hors garde-corps ?"),
    "terrace.support_dependency": Lead("Sous-face, poteau, console ou encastrement : les contacts avec la structure et le sol sont-ils contrôlables ?",
       ("construction.support_contact", "masonry.separate_mass_topology")),
    "terrace.rail_only_candidate": Lead("Les bords détectés sont-ils seulement ceux de la lisse et des montants ?",
       ("terrace.fascia_only",)),
    "terrace.fascia_only": Lead("Une rive ou un bandeau est visible : le noter sans en déduire une surface ni la profondeur."),
    "terrace.depth_viewpoint_alternative": Lead("Un angle oblique ou une deuxième vue révèle-t-il le bord arrière occulté ?"),
    "terrace.confirmed_ruler": Lead("Une source indépendante établit-elle une longueur sur le plan du plateau, sans garde-corps ni convention arbitraire ?"),
}


ROOT_LEADS = {
    "utility_pole": ("vertical_candidate",), "curb": ("parallel_edges",), "paint_band": ("color_edge",),
    "terrain": ("street_wall_tie", "foreground_edge", "ground_contact_candidate"),
    "opening": ("aperture_candidate", "missing_render_candidate"), "gutter": ("eave_line",),
    "construction": ("raised_platform", "wall_roof_contact", "linear_edge"),
    "stair": ("tread_identity", "route_candidate"), "terrace": ("platform_candidate",),
    "chimney": ("roof_protrusion",), "masonry": ("solid_volume_candidate",),
    "neighbor": ("host_identity",),
}

# The observation keys are deliberately about something checkable. Even when
# one model is supported, its open competitors remain in the report.
HYPOTHESES = {
    "utility_pole": (("electric_distribution_support", ("support_type",), ()),
                     ("other_street_fixture", (), ("support_type",))),
    "curb": (("installed_curb", ("parallel_edges", "curb_profile"), ()),
             ("width_of_joint_or_level_transition", (), ("curb_profile",))),
    "paint_band": (("material_boundary", ("persistent_material_boundary", "material_change"), ()),
                   ("decorative_band", ("persistent_material_boundary",), ("material_change",)),
                   ("shadow_or_appearance_only", (), ("persistent_material_boundary",))),
    "terrain": (("grade_break", ("ground_break",), ()), ("continuous_grade", (), ("ground_break",))),
    "opening": (("catalogue_comparable_opening", ("host_identity", "dimension_type_compatible"), ()),
                ("other_aperture_or_nonstandard_opening", (), ("dimension_type_compatible",)),
                ("missing_model_opening", ("missing_render_candidate", "frame_depth", "host_identity"), ()),
                ("occluded_or_surface_panel", ("occlusion_alternative",), ())),
    "neighbor": (("separately_located_host", ("host_identity", "metric_depth_relation"), ()),
                 ("ambiguous_host", (), ("host_identity",))),
    "gutter": (("rainwater_gutter", ("downpipe_junction", "section_visible"), ()),
               ("eave_fascia_only", (), ("downpipe_junction",))),
    "construction": (("planked_raised_platform", ("raised_platform", "board_repetition", "support_contact"), ()),
                     ("solid_platform_or_visible_coating", ("raised_platform",), ("board_repetition",)),
                     ("guardrail_with_visible_pickets", ("repeated_pickets_below_edge","raised_platform"), ()),
                     ("fence_louvers_or_repeated_cladding", ("repeated_pickets_below_edge",), ("raised_platform",))),
    "stair": (("continuous_stairs", ("tread_identity", "continuous_run"), ()),
              ("unconfirmed_stair_or_nonwalkable_surface", (), ("continuous_run",)),
              ("return_via_landing", ("route_candidate", "turn_landing", "landing_deck_tie"), ())),
    "chimney": (("roof_hosted_stack", ("host_roof_confirmed", "shape_signature", "base_contact"), ()),
                ("adjacent_roof_or_ambiguous_protrusion", ("roof_protrusion",), ("host_roof_confirmed",))),
    "masonry": (("separate_returning_solid", ("corner_return", "separate_mass_topology"), ()),
                ("surface_pattern_or_irregular_masonry", ("plaster_or_stone_alternative",), ())),
    "terrace": (("bounded_deck_or_slab", ("surface_outline", "width_edges", "depth_edges"), ()),
                ("rail_or_fascia_only", ("rail_only_candidate",), ("surface_outline",))),
}

_EXTRA_GATES = (
    CueGate("curb", LEADS["curb.installed_dimension_compatible"].question,
            ("installed_dimension_compatible",)),
    CueGate("stair", LEADS["stair.dimension_prior_applicable"].question, ("dimension_prior_applicable",)),
    CueGate("gutter", LEADS["gutter.catalogue_model_confirmed"].question,
            ("downpipe_junction", "section_visible", "catalogue_model_confirmed", "section_dimension_compatible",
             "metric_plane")),
    CueGate("construction", LEADS["construction.board_model_confirmed"].question,
            ("board_repetition", "board_model_confirmed", "board_metric_plane")),
)


@dataclass(frozen=True)
class DimensionalPath:
    id: str
    family: str
    quantity: str
    mode: str
    requirements: tuple[str, ...]
    sources: tuple[str, ...] = ()


DIMENSIONAL_PATHS = (
    DimensionalPath("deck_plan_depth", "terrace", "terrace_depth", "relative_geometry",
        ("terrace.surface_outline", "terrace.depth_edges", "terrace.depth_transfer")),
    DimensionalPath("deck_plan_width", "terrace", "terrace_width", "relative_geometry",
        ("terrace.surface_outline", "terrace.width_edges", "terrace.width_transfer")),
    DimensionalPath("deck_datum_height", "terrace", "terrace_deck_height", "relative_geometry",
        ("terrace.surface_outline", "terrace.threshold_contact", "terrace.height_transfer")),
    DimensionalPath("deck_independent_depth", "terrace", "terrace_depth", "conditional_metric",
        ("terrace.surface_outline", "terrace.depth_edges", "terrace.depth_transfer",
         "terrace.confirmed_ruler")),
    DimensionalPath("chimney_product_transfer", "chimney", "building_width", "conditional_metric",
        ("chimney.host_roof_confirmed", "chimney.base_contact", "chimney.exact_model",
         "chimney.visible_catalogue_axis", "chimney.metric_transfer"), ("poujoulat-roof-outlets",)),
    DimensionalPath("masonry_module_transfer", "masonry", "building_width", "conditional_metric",
        ("masonry.corner_return", "masonry.module_repetition", "masonry.exact_module",
         "masonry.visible_pitch_compatible", "masonry.metric_transfer"), ("fabemi-concrete-blocks",)),
    DimensionalPath("stair_count_and_rise", "stair", "stair_total_rise", "conditional_metric",
        ("stair.tread_identity", "stair.continuous_run", "stair.metric_depth_relation",
         "stair.dimension_prior_applicable")),
    DimensionalPath("terrain_signed_order", "terrain", "relative_grade_levels", "relative_geometry",
        ("terrain.shared_vertical_datum", "terrain.separate_grade_levels")),
)


def _path_status(path, values):
    missing = [key for key in path.requirements if values.get(key) is None]
    contradicted = [key for key in path.requirements if values.get(key) is False]
    status = ("contradicted" if contradicted else "unresolved" if missing else
              "prerequisites_met_relative" if path.mode == "relative_geometry" else
              "prerequisites_met_metric")
    return {"id": path.id, "family": path.family, "quantity": path.quantity,
            "mode": path.mode, "status": status, "unknown": missing,
            "contradicted": contradicted, "source_ids": list(path.sources),
            "estimate": None}


def _evaluate_dimensional_paths(values, active_families):
    return [_path_status(path, values) for path in DIMENSIONAL_PATHS
            if path.family in active_families]


def transfer_documented_dimension(inquiry, path_id, reference_length, target_to_reference_ratio,
                                  *, source_id, object_id, metric_chain, shared_assumptions=()):
    """Combine explicit external interval and rectified/triangulated ratio.

    No catalogue value resides in a path, and a relative ratio is not a
    measurement. Callers must verify both intervals refer to the same axis
    and supply shared calibration assumptions for dependence checks.
    """
    path = next((p for p in DIMENSIONAL_PATHS if p.id == path_id), None)
    if path is None or path.mode != "conditional_metric":
        raise ValueError("An explicit metric path is required")
    proved = any(row["id"] == path_id and row["status"] == "prerequisites_met_metric"
                 for row in inquiry["dimensional_paths"])
    if path.sources and source_id not in path.sources:
        raise ValueError("Reference source does not match the path")
    if not isinstance(reference_length, Interval) or not isinstance(target_to_reference_ratio, Interval):
        raise ValueError("Source length and target-to-reference ratio need positive bounded intervals")
    return ScaleEvidence(path.family, object_id, source_id, metric_chain,
                         reference_length.times(target_to_reference_ratio), proved,
                         path.quantity, shared_assumptions)


def investigate(observations, *, probe=None, max_rounds=4, max_questions=64):
    """Expand verified clues in rounds, revisiting alternatives when more evidence arrives.

    `observations` are already established tri-state clues, keyed by family.
    Optional local `probe(family, key)` inspects a requested clue and returns
    a tri-state value. It receives only known keys, never documents or inferred
    hypotheses. A false result can refute a hypothesis; None cannot. Each
    question is explored once, with budget exhaustion reported separately.
    """
    if not isinstance(max_rounds, int) or not isinstance(max_questions, int) or min(max_rounds, max_questions) < 1:
        raise ValueError("Positive inquiry limits are required")
    values = {}
    for family, found in observations.items():
        for key, value in found.items():
            _check_clue(value)
            values[f"{family}.{key}"] = value
    queue = deque()
    for family, roots in ROOT_LEADS.items():
        if family in observations:
            queue.extend((f"{family}.{key}", 1, None) for key in roots)
    # A directly observed follow-up seeds its own inquiry even when an upstream
    # prerequisite could not be inspected. It cannot certify that prerequisite.
    queue.extend((key, 1, None) for key, value in sorted(values.items()) if value is True and key in LEADS)
    visited, events, deferred = set(), [], {}
    while queue:
        node, depth, trigger = queue.popleft()
        if node in visited:
            continue
        if depth > max_rounds or len(events) >= max_questions:
            deferred.setdefault(node, {"key": node, "reason": "round_limit" if depth > max_rounds else "question_limit"})
            continue
        visited.add(node)
        family, key = node.split(".")
        lead = LEADS[node]
        value = values.get(node)
        origin = "supplied" if value is not None else "unresolved"
        if value is None and probe is not None:
            value = probe(family, key)
            _check_clue(value)
            if value is not None:
                values[node] = value
                origin = "probe"
        events.append({"key": node, "round": depth, "trigger": trigger, "question": lead.question,
                       "answer": value, "origin": origin})
        children = lead.yes if value is True else lead.no if value is False else lead.unknown
        queue.extend((child, depth + 1, node) for child in children)
    active_families = set(observations) | {event["key"].split(".")[0] for event in events}
    gate_reports, hypotheses = {}, {}
    docs = {}
    for family in ROOT_LEADS:
        if family not in active_families:
            continue
        observed = {key.split(".", 1)[1]: value for key, value in values.items() if key.startswith(f"{family}.")}
        checks = [gate.check(observed) for gate in (*CUE_GATES, *_EXTRA_GATES) if gate.family == family]
        missing = list(dict.fromkeys(key for gate in checks for key in gate["missing"]))
        gate_reports[family] = {"eligible_for_scale": bool(checks) and not missing,
                                "missing": missing,
                                "geometric_only": not bool(checks)}
        hypotheses[family] = [_evaluate_hypothesis(observed, *record) for record in HYPOTHESES[family]]
        docs[family] = [asdict(reference) for reference in lookup_references(family)]
    return {"events": events, "open_questions": [event["key"] for event in events if event["answer"] is None],
            "deferred": [value for key, value in deferred.items() if key not in visited],
            "hypotheses": hypotheses, "scale_gates": gate_reports, "references": docs,
            "dimensional_paths": _evaluate_dimensional_paths(values, active_families)}


def _check_clue(value):
    if value is not None and type(value) is not bool:
        raise ValueError("A clue is True, False or None; inference confidence is not an observation")


def _evaluate_hypothesis(observed, name, positive, negative):
    expected = [(key, True) for key in positive] + [(key, False) for key in negative]
    hits = [key for key, value in expected if observed.get(key) is value]
    conflicts = [key for key, value in expected if observed.get(key) is (not value)]
    unknowns = [key for key, _ in expected if observed.get(key) is None]
    status = "contradicted" if conflicts else "supported_provisionally" if expected and not unknowns else "open"
    return {"name": name, "status": status, "support": hits, "conflicts": conflicts, "unresolved": unknowns}


@dataclass(frozen=True)
class ScaleEvidence:
    """An interval for one target quantity after transferring a named reference.

    Use the same `family` for repeated openings, even when separate products
    or views were used. Tag every common metric transfer and other known
    assumptions so correlated intervals are not counted as independent.
    """
    family: str
    object_id: str
    reference_id: str
    metric_chain: str
    estimate: Interval
    requirements_met: bool
    quantity: str = "building_width"
    shared_assumptions: tuple[str, ...] = ()

    def __post_init__(self):
        provenance = (self.family, self.object_id, self.reference_id, self.metric_chain, self.quantity)
        if any(not isinstance(value, str) or not value.strip() for value in provenance):
            raise ValueError("An estimate needs named provenance and a target quantity")
        if not isinstance(self.estimate, Interval) or type(self.requirements_met) is not bool:
            raise ValueError("An estimate needs an Interval and an explicit eligibility decision")
        if isinstance(self.shared_assumptions, str) or any(
                not isinstance(key, str) or not key.strip() for key in self.shared_assumptions):
            raise ValueError("Invalid shared assumptions")

    @property
    def dependencies(self):
        return {("family", self.family), ("object", self.object_id), ("reference", self.reference_id),
                ("transfer", self.metric_chain), *(("assumption", key) for key in self.shared_assumptions)}


def fuse_scale(evidence, *, quantity="building_width"):
    """Audit corroboration without averaging incompatible estimates.

    Connected components retain the *envelope* of dependent alternatives.
    Distinct components must overlap before allowing any provisional fused
    center. The recommended display range remains the conservative union
    envelope, not an unjustified narrower confidence interval. Overlap is
    reported separately for sensitivity, never certified as ground truth.
    """
    evidence = tuple(evidence)
    eligible, rejected = [], []
    for record in evidence:
        if record.quantity != quantity:
            rejected.append({"object_id": record.object_id, "reason": "different_target"})
        elif not record.requirements_met:
            rejected.append({"object_id": record.object_id, "reason": "unmet_evidence_gate"})
        else:
            eligible.append(record)

    components = []
    remaining = set(range(len(eligible)))
    while remaining:
        component = [min(remaining)]
        remaining.remove(component[0])
        dependencies = set()
        for index in component:
            dependencies.update(eligible[index].dependencies)
            neighbors = {j for j in remaining if eligible[j].dependencies & dependencies}
            component.extend(sorted(neighbors))
            remaining.difference_update(neighbors)
        components.append(component)

    groups = []
    for members in components:
        votes = [eligible[i] for i in members]
        groups.append({
            "members": [asdict(vote) for vote in votes],
            "families": sorted({vote.family for vote in votes}),
            "interval": asdict(Interval(min(vote.estimate.low for vote in votes),
                                      median(vote.estimate.center for vote in votes),
                                      max(vote.estimate.high for vote in votes))),
        })

    result = {"quantity": quantity, "eligible_group_count": len(groups),
              "groups": groups, "rejected": rejected, "estimate": None, "agreement_core": None,
              "agreement_regions": [], "status": "no_eligible"}
    if not groups:
        return result

    # A group's dependence envelope is a useful display summary, not evidence
    # for the gaps between unrelated alternative hypotheses.
    regions = _coverage(groups[0])
    for group in groups[1:]:
        regions = _merge_ranges((max(a, c), min(b, d)) for a, b in regions
                                for c, d in _coverage(group) if max(a, c) <= min(b, d))
    result["agreement_regions"] = [list(region) for region in regions]
    if len(groups) == 1:
        result.update(status="single_dependency_group", estimate=groups[0]["interval"] if len(regions) == 1 else None)
        return result
    if not regions:
        result.update(status="conflicting_references")
        return result
    if len(regions) > 1:
        result.update(status="multiple_agreement_regions")
        return result
    common_low, common_high = regions[0]
    intervals = [group["interval"] for group in groups]
    center = min(common_high, max(common_low, median(interval["center"] for interval in intervals)))
    result.update(status="corroborated_provisionally",
                  estimate=asdict(Interval(min(interval["low"] for interval in intervals), center,
                                           max(interval["high"] for interval in intervals))),
                  agreement_core=[common_low, common_high])
    return result


def _coverage(group):
    return _merge_ranges((vote["estimate"]["low"], vote["estimate"]["high"]) for vote in group["members"])


def _merge_ranges(ranges):
    merged = []
    for low, high in sorted(ranges):
        if merged and low <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(high, merged[-1][1]))
        else:
            merged.append((low, high))
    return merged
