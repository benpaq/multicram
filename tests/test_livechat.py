"""Parser tests for viewer chat (no network)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from common.livechat import (channel_page, find_live_video, find_channel_id, parse_chat_page, parse_yt_actions,  # noqa
                             next_continuation, parse_twitch_line, apply_emotes, emotes_from_json)

ok = 0


def check(c, what):
    global ok
    assert c, "FAILED: " + what
    ok += 1
    print("  ok -", what)


check(channel_page("UCabcdefghijklmnopqrstuv") == ("https://www.youtube.com/channel/UCabcdefghijklmnopqrstuv/live", None), "channel ID")
check(channel_page("@benpaq") == ("https://www.youtube.com/@benpaq/live", None), "@handle")
check(channel_page("https://www.youtube.com/@RegurgitatedTV/streams")[0] == "https://www.youtube.com/@RegurgitatedTV/live", "channel link")
check(channel_page("https://youtu.be/dQw4w9WgXcQ") == (None, "dQw4w9WgXcQ"), "video link")
check(channel_page("https://www.youtube.com/live/dQw4w9WgXcQ?si=x") == (None, "dQw4w9WgXcQ"), "live link")
live = '<link rel="canonical" href="https://www.youtube.com/watch?v=AAAAAAAAAAA">..."isLiveNow":true..."channelId":"UCabcdefghijklmnopqrstuv"'
check(find_live_video(live) == "AAAAAAAAAAA" and find_channel_id(live) == "UCabcdefghijklmnopqrstuv", "detects live video + channel")
check(find_live_video(live.replace('"isLiveNow":true', '"isUpcoming":true')) is None, "skips scheduled streams")
check(find_live_video('<link rel="canonical" href="https://www.youtube.com/channel/UCx">') is None, "not live")
page = 'ytcfg.set({"INNERTUBE_API_KEY":"KEY123","INNERTUBE_CONTEXT_CLIENT_VERSION":"2.2025"}) ... "continuation":"CONT1" ...'
check(parse_chat_page(page) == ("KEY123", "2.2025", "CONT1"), "chat page bootstrap")
actions = [
    {"addChatItemAction": {"item": {"liveChatTextMessageRenderer": {
        "id": "m1", "authorName": {"simpleText": "Lucy"}, "timestampUsec": "1700000000000000",
        "message": {"runs": [{"text": "hi "}, {"emoji": {"emojiId": "\U0001F44B", "shortcuts": [":wave:"]}},
                             {"emoji": {"emojiId": "UCx/abc", "shortcuts": [":yt:"], "isCustomEmoji": True,
                                        "image": {"thumbnails": [{"url": "https://yt3.ggpht.com/e.png"}]}}}]},
        "authorBadges": [{"liveChatAuthorBadgeRenderer": {"icon": {"iconType": "MODERATOR"}, "tooltip": "Moderator"}}]}}}},
    {"addChatItemAction": {"item": {"liveChatPaidMessageRenderer": {
        "id": "m2", "authorName": {"simpleText": "Tipper"}, "purchaseAmountText": {"simpleText": "$5.00"},
        "message": {"runs": [{"text": "gg"}]}}}}},
    {"addChatItemAction": {"item": {"liveChatMembershipItemRenderer": {
        "id": "m3", "authorName": {"simpleText": "Newbie"}, "headerSubtext": {"runs": [{"text": "Welcome to the club"}]}}}}},
    {"markChatItemAsDeletedAction": {}},
]
ms = parse_yt_actions(actions)
check(len(ms) == 3 and ms[0]["author"] == "Lucy" and ms[0]["badges"] == ["mod"], "YouTube text message + mod badge")
check(ms[0]["runs"][1] == {"t": "\U0001F44B"} and ms[0]["runs"][2]["e"].endswith("e.png"), "YouTube emoji + custom emote")
check(ms[1]["kind"] == "superchat" and ms[1]["amount"] == "$5.00", "Super Chat")
check(ms[2]["kind"] == "member" and "Welcome" in ms[2]["runs"][0]["t"], "new member")
cont = {"continuationContents": {"liveChatContinuation": {"continuations": [
    {"timedContinuationData": {"continuation": "NEXT", "timeoutMs": 4000}}]}}}
check(next_continuation(cont) == ("NEXT", 4000), "next continuation")
line = ("@badge-info=;badges=moderator/1;color=#FF0000;display-name=Spud;emotes=25:6-10;id=abc;tmi-sent-ts=1700000000000 "
        ":spud!spud@spud.tmi.twitch.tv PRIVMSG #dpear :hello Kappa !")
tw = parse_twitch_line(line)
check(tw["author"] == "Spud" and tw["badges"] == ["mod"] and tw["color"] == "#FF0000", "Twitch message + badges")
check(tw["runs"][1]["alt"] == "Kappa" and "emoticons/v2/25" in tw["runs"][1]["e"] and tw["runs"][2]["t"] == " !", "Twitch emote")
check(parse_twitch_line(":tmi.twitch.tv 001 justinfan :Welcome") is None, "ignores non-chat lines")
em = emotes_from_json([{"id": "54fa925e01e468494b85b54d", "code": "OMEGALUL"}])
em.update(emotes_from_json({"emote_set": {"emotes": [{"name": "Clap", "data": {"host": {"url": "//cdn.7tv.app/emote/X"}}}]}}))
r = apply_emotes([{"t": "lol OMEGALUL Clap"}], em)
check(r[0] == {"t": "lol "} and r[1]["alt"] == "OMEGALUL" and r[-1]["e"] == "https://cdn.7tv.app/emote/X/1x.webp", "BTTV + 7TV emotes")
print(f"\nALL {ok} CHAT PARSER CHECKS PASSED")
