"""Conservative functional alternatives to classify observed architectural objects.

This is domain knowledge, not photo evidence, a dimension estimator, or a code
compliance checklist. Positive and excluding clues require in-context evidence;
absence of a clue, particularly behind an occlusion, is not exclusion.
"""
from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType
from typing import Final, Literal

from .scene.architectural_priors import OpeningPriorQuery, france_residential_opening_priors_v01
from .scene.scale_estimation import ArchitecturalDimensionPrior
from .survey.reasoning import QuestionImpact

Family = Literal["opening", "staircase", "raised_platform"]
ResolutionKind = Literal["additional_view", "user_measurement", "user_semantic_confirmation", "cross_view_fusion", "remain_unknown"]
FUNCTIONAL_CATALOG_VERSION: Final = "functional-architecture-v1"


@dataclass(frozen=True)
class FunctionalClue:
    key: str
    description: str
    weight: int


@dataclass(frozen=True)
class FunctionalQuestion:
    key: str
    text: str
    resolution_kind: ResolutionKind
    impact: QuestionImpact
    suggested_evidence: str
    resolves: tuple[str, ...]


@dataclass(frozen=True)
class FunctionalHypothesis:
    key: str
    family: Family
    label: str
    function: str
    supporting_clues: tuple[FunctionalClue, ...]
    excluding_clues: tuple[FunctionalClue, ...]
    required_relations: tuple[str, ...]
    metrics: tuple[str, ...]
    questions: tuple[FunctionalQuestion, ...]


CLUES: Final = MappingProxyType({
    c.key: c for c in (
        FunctionalClue("daylight_glazing", "Vitrage qui laisse entrer la lumière de l’extérieur dans un local, sans preuve de passage.", 4),
        FunctionalClue("raised_sill", "Allège située au-dessus du plancher intérieur, vue ou mesurée.", 2),
        FunctionalClue("window_hardware", "Ferrures propres à une ouverture de fenêtre, constatées de près.", 3),
        FunctionalClue("enclosed_storage_recess", "Renfoncement fermé à fond proche, avec étagères, rangement ou équipement accessible.", 5),
        FunctionalClue("cabinet_hardware", "Petits vantaux ou fermetures donnant sur un coffret, une niche ou un rangement.", 3),
        FunctionalClue("airflow_grille", "Grille ou lames ajourées correspondant à une circulation d’air, et pas seulement un motif décoratif.", 4),
        FunctionalClue("connected_duct", "Conduit, extracteur ou chemin d’air identifié physiquement derrière l’ouverture.", 5),
        FunctionalClue("walkthrough_threshold", "Seuil permettant un passage entre deux surfaces ou espaces atteignables.", 5),
        FunctionalClue("door_hardware", "Charnières, poignée ou rail à l’échelle d’un passage, liés à un vantail identifié.", 3),
        FunctionalClue("transparent_door_leaf", "Vantail vitré identifié comme élément mobile d’un passage (et non simple vitrage).", 3),
        FunctionalClue("fixed_blocking_back", "Fond fermé continu constaté derrière l’élément, incompatible avec un passage de personne.", 5),
        FunctionalClue("through_opening_to_room", "Passage d’une personne jusqu’à un local attesté, au-delà d’un simple coffret ou conduit.", 5),
        FunctionalClue("solid_sealed_panel", "Panneau plein étanche sans canal d’air, constaté sur les faces ou à l’intérieur.", 4),
        FunctionalClue("repeated_access_treads", "Suite de surfaces horizontales à hauteurs progressives, orientées selon un chemin praticable et reliées entre elles.", 5),
        FunctionalClue("continuous_walkable_slope", "Pente continue et praticable reliant deux surfaces de circulation ; absence de marches constatée sur le trajet entier.", 5),
        FunctionalClue("linked_levels", "Origine et débouché du parcours reliés à deux niveaux mesurables distincts.", 4),
        FunctionalClue("intermediate_horizontal_transfer", "Surface horizontale intercalée entre deux tronçons d’un même parcours.", 5),
        FunctionalClue("stepped_structure_not_walkable", "Relief à redents observé mais sans surfaces de marche raccordées ou chemin d’accès.", 5),
        FunctionalClue("same_level_surface", "Origine et arrivée au même niveau, sans dénivelé le long de la surface candidate.", 4),
        FunctionalClue("horizontal_route_surface", "Surface horizontale franchie pour changer de direction, atteindre une porte ou reprendre un trajet.", 4),
        FunctionalClue("walkable_outdoor_area", "Surface extérieure praticable dont l’usage dépasse la seule traversée d’un seuil ou d’une volée.", 4),
        FunctionalClue("bearing_ground_or_substructure", "Surface portée par le sol, une structure inférieure continue ou des appuis indépendants identifiés.", 4),
        FunctionalClue("projecting_from_upper_level", "Surface en saillie au-dessus du vide, reliée à un niveau supérieur du bâtiment.", 4),
        FunctionalClue("building_bearing_connection", "Appui sur le bâtiment ou suspension/liaison porteuse attestée ; pas seulement une proximité à la façade.", 5),
        FunctionalClue("access_only_transfer", "Surface dont l’empreinte et les accès montrent un rôle de transfert uniquement, sans prolongement d’usage visible.", 3),
        FunctionalClue("built_on_grade", "Appui directement sur le sol au niveau de la circulation, constaté sous l’ensemble de la surface.", 5),
        FunctionalClue("nonwalkable_roof", "Couverture non praticable confirmée, sans usage de circulation ni plancher porteur attesté.", 5),
    )
})


def _clues(*keys: str) -> tuple[FunctionalClue, ...]:
    return tuple(CLUES[k] for k in keys)


def _q(key: str, text: str, mode: ResolutionKind, evidence: str,
       *resolves: str, impact: QuestionImpact = QuestionImpact.HIGH) -> FunctionalQuestion:
    return FunctionalQuestion(key, text, mode, impact, evidence, resolves)


_CLOSURE = _q(
    "opening_components", "Que voit-on derrière la fermeture : la pièce, une niche fermée ou un conduit ?",
    "additional_view", "Vue rapprochée panneau ouvert ou prise depuis l’autre côté ; vue avec un repère de taille.",
    "through_opening_to_room", "fixed_blocking_back", "enclosed_storage_recess", "connected_duct",
)
_THRESHOLD = _q(
    "opening_threshold", "Le seuil relie-t-il deux espaces accessibles, et le sol atteint-il l’ouverture ?",
    "cross_view_fusion", "Vue intérieure et extérieure sur le même seuil, avec les surfaces d’arrivée visibles.",
    "walkthrough_threshold", "raised_sill", "threshold_connected",
)
_PATH = _q(
    "route_continuity", "Quel trajet praticable relie le départ au débouché, et est-il en marches, en pente continue ou horizontal ?",
    "additional_view", "Vue de profil montrant le premier appui, le trajet complet, les paliers et la surface d’arrivée.",
    "repeated_access_treads", "continuous_walkable_slope", "horizontal_route_surface", "linked_levels",
    "connects_distinct_levels", "connected_to_access",
)
_ELEVATIONS = _q(
    "route_levels", "Quelle est la différence de hauteur entre le départ et l’arrivée ?",
    "user_measurement", "Mesure verticale entre deux surfaces praticables identifiées ; ne pas estimer d’après la perspective brute.",
    "from_z_m", "to_z_m", "total_rise_m", "grade_percent", "linked_levels",
)
_SUPPORTS = _q(
    "platform_load_path", "Sur quoi la surface repose-t-elle, et où la charge est-elle reprise ?",
    "additional_view", "Vue sous la surface et des jonctions avec la façade, le terrain, les poutres ou les poteaux.",
    "bearing_ground_or_substructure", "building_bearing_connection", "has_load_path", "built_on_grade",
)
_PLATFORM_ACCESS = _q(
    "platform_access", "À quoi sert cette surface et par quel seuil, escalier ou passage y accède-t-on ?",
    "user_semantic_confirmation", "Indication de l’usage réel, complétée si possible par une vue des portes et parcours reliés.",
    "access_only_transfer", "horizontal_route_surface", "walkable_outdoor_area", "connected_to_access",
)

FUNCTIONAL_CATALOG: Final = MappingProxyType({
    "opening": (
        FunctionalHypothesis(
            "window", "opening", "Fenêtre", "Éclaire un local ; peut aussi l’aérer mais n’est pas un passage par défaut.",
            _clues("daylight_glazing", "raised_sill", "window_hardware"),
            _clues("walkthrough_threshold", "enclosed_storage_recess"),
            ("opens_to_room",), ("width_m", "height_m", "sill_height_m"), (_THRESHOLD, _CLOSURE),
        ),
        FunctionalHypothesis(
            "cabinet", "opening", "Placard ou coffret", "Donne accès à un rangement ou à un équipement, sans desservir une pièce.",
            _clues("enclosed_storage_recess", "cabinet_hardware", "fixed_blocking_back"),
            _clues("walkthrough_threshold", "through_opening_to_room"),
            ("opens_to_recess",), ("width_m", "height_m", "recess_depth_m"), (_CLOSURE,),
        ),
        FunctionalHypothesis(
            "ventilation", "opening", "Ventilation", "Laisse passer l’air vers un conduit ou un volume ventilé, sans passage de personne.",
            _clues("airflow_grille", "connected_duct"),
            _clues("solid_sealed_panel", "walkthrough_threshold"),
            ("opens_to_air_path",), ("width_m", "height_m"), (_CLOSURE,),
        ),
        FunctionalHypothesis(
            "door", "opening", "Porte ou porte vitrée", "Donne un passage entre des espaces accessibles ; peut aussi apporter de la lumière.",
            _clues("walkthrough_threshold", "door_hardware", "transparent_door_leaf", "through_opening_to_room"),
            _clues("fixed_blocking_back", "enclosed_storage_recess"),
            ("threshold_connected",), ("width_m", "height_m", "threshold_z_m"), (_THRESHOLD, _CLOSURE),
        ),
    ),
    "staircase": (
        FunctionalHypothesis(
            "staircase", "staircase", "Escalier", "Assure une circulation entre deux niveaux par des marches reliées.",
            _clues("repeated_access_treads", "linked_levels"),
            _clues("continuous_walkable_slope", "stepped_structure_not_walkable"),
            ("connects_distinct_levels", "connected_to_access"),
            ("from_z_m", "to_z_m", "total_rise_m", "step_count", "step_rise_m", "step_run_m", "clear_width_m"),
            (_PATH, _ELEVATIONS),
        ),
        FunctionalHypothesis(
            "ramp", "staircase", "Rampe", "Assure une circulation entre deux niveaux sur une pente continue.",
            _clues("continuous_walkable_slope", "linked_levels"),
            _clues("repeated_access_treads", "same_level_surface"),
            ("connects_distinct_levels", "connected_to_access"),
            ("from_z_m", "to_z_m", "grade_percent", "run_m", "clear_width_m"),
            (_PATH, _ELEVATIONS),
        ),
        FunctionalHypothesis(
            "intermediate_landing", "staircase", "Palier intermédiaire", "Assure le transfert horizontal entre deux tronçons.",
            _clues("intermediate_horizontal_transfer", "horizontal_route_surface"),
            _clues("continuous_walkable_slope", "repeated_access_treads"),
            ("connected_to_access",), ("top_z_m", "clear_width_m", "depth_m"), (_PATH,),
        ),
    ),
    "raised_platform": (
        FunctionalHypothesis(
            "terrace", "raised_platform", "Terrasse", "Offre une surface extérieure praticable au-delà du simple passage, avec appui identifiable.",
            _clues("walkable_outdoor_area", "bearing_ground_or_substructure", "building_bearing_connection"),
            _clues("access_only_transfer", "nonwalkable_roof"),
            ("connected_to_access", "has_load_path"), ("top_z_m", "width_m", "depth_m"),
            (_SUPPORTS, _PLATFORM_ACCESS),
        ),
        FunctionalHypothesis(
            "balcony", "raised_platform", "Balcon", "Offre une surface extérieure en saillie, accessible depuis un niveau supérieur et portée par une liaison attestée.",
            _clues("projecting_from_upper_level", "building_bearing_connection", "bearing_ground_or_substructure", "walkable_outdoor_area"),
            _clues("built_on_grade", "nonwalkable_roof"),
            ("connected_to_access", "has_load_path"), ("top_z_m", "width_m", "depth_m", "projection_m"),
            (_SUPPORTS, _PLATFORM_ACCESS),
        ),
        FunctionalHypothesis(
            "landing", "raised_platform", "Palier d’accès", "Sert principalement de transfert entre un seuil et un chemin, un escalier ou une rampe.",
            _clues("horizontal_route_surface", "access_only_transfer", "intermediate_horizontal_transfer",
                   "bearing_ground_or_substructure", "building_bearing_connection"),
            _clues("nonwalkable_roof"),
            ("connected_to_access", "has_load_path"), ("top_z_m", "clear_width_m", "depth_m"),
            (_SUPPORTS, _PLATFORM_ACCESS),
        ),
    ),
})


def functional_hypotheses(family: str) -> tuple[FunctionalHypothesis, ...]:
    """Get candidates for an explicit family; unsupported families don't default."""
    try:
        return FUNCTIONAL_CATALOG[family]
    except KeyError:
        raise ValueError(f"unknown functional family: {family!r}") from None


def opening_priors_for(hypothesis_key: str, *, country_context: str | None = None,
                       leaf_count: int | None = None) -> tuple[ArchitecturalDimensionPrior, ...]:
    """Opt-in statistical scale priors; never assign them as object dimensions."""
    if country_context != "FR" or hypothesis_key not in {"window", "door"}:
        return ()
    semantic = "window" if hypothesis_key == "window" else "door_or_glazed_door"
    return tuple(france_residential_opening_priors_v01(OpeningPriorQuery(
        semantic_type=semantic, leaf_count=leaf_count, country_context="FR",
    )))
