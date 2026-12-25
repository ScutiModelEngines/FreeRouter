from freerouter.media.body import Body


def test_agnes_video_gets_the_mode_it_requires():
    body = Body({"prompt": "x"})
    assert body.request("agnes/agnes-video-2.5-flash")["json"]["mode"] == "text"
    assert "mode" not in body.request("a/film:free")["json"]
    assert Body({"prompt": "x", "mode": "keyframe"}).request("agnes/agnes-video-2.5")["json"]["mode"] == "keyframe"
