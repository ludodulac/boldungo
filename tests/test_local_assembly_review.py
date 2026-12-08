from PIL import Image
import pytest

from brickhouse.vision.local_assembly_review import LoopbackVLM, compare_views, parse_review, thumbnail


class Offline:
    def __init__(self, replies):
        self.replies = iter(replies)
        self.frames = []

    def ask(self, prompt, frames):
        self.frames.append(frames)
        return next(self.replies), 0.1


def reply(choice, issue="shape"):
    return ('{"choice":"%s","issue":"%s","cue":"arched section"}' % (choice, issue))


@pytest.fixture
def frames(tmp_path):
    out = []
    for i, colour in enumerate(("blue", "white", "black")):
        path = tmp_path / f"{i}.jpg"
        exif = Image.Exif()
        exif[0x010E] = "do not send"
        Image.new("RGB", (200, 190), colour).save(path, exif=exif)
        out.append(path)
    return out


def test_order_swapped_proposal_stays_unverified(frames):
    client = Offline([reply("A"), reply("B")])
    result = compare_views(client, [frames[0]], *frames[1:], feature="roof_join")
    assert result["proposal"]["pick"] == "first"
    assert result["verified"] is False
    assert client.frames[0][0] == client.frames[1][0]
    assert client.frames[0][1:] == client.frames[1][1:][::-1]


@pytest.mark.parametrize("a,b",[(reply("B"),reply("B")), (reply("UNKNOWN"), reply("A")),
                                (reply("A"),reply("B","camera")), ("move a wall",reply("A"))])
def test_position_bias_or_incomparable_cues_abstain(frames, a, b):
    client = Offline([a,b])
    assert compare_views(client, [frames[0]], *frames[1:], feature="eaves")["proposal"] is None


def test_exif_and_untrusted_output_do_not_pass(frames):
    assert b"do not send" not in thumbnail(frames[0])
    assert not parse_review(reply("A").replace('"cue"', '"command"')).parsed
    assert not parse_review(reply("A").replace('"A"', '[]')).parsed
    with pytest.raises(ValueError):
        LoopbackVLM(443, "secret")
    with pytest.raises(ValueError):
        compare_views(Offline([]), [frames[0]], frames[1], frames[1], feature="roof")


def test_vlm_does_not_authorize_rollback():
    from brickhouse.vision.local_assembly_review import as_progressive_hint
    from brickhouse.vision.progressive_architecture import reconstruct
    result = reconstruct({"views":[{"id":f"P{i}"} for i in range(1,6)]},
        review=lambda level, model, memory: [
            as_progressive_hint({"order_consistent":True, "proposal":{"pick":"second"},
                                 "verified":True, "verdict":"contradicts", "target_stage":1},
                                stage=level, candidate_id=model["id"], source_ids=["P1", "P2"])
        ])
    assert not result["events"]
    assert len(result["stages"]) == 6
    assert all(not row["verified"] and row["verdict"]=="uncertain" for row in result["review_log"])
