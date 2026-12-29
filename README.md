# Weather

Outlook: https://sconover.github.io/weather/ · Facts: https://sconover.github.io/weather/facts/

Daily weather, road and ski conditions for Reno and nearby, from the National Weather Service, the Mt. Rose snow report and Donner Lake Inn's Caltrans page. `build.py` makes the facts and `judge.py` colors each hour for driving and skiing by the limits in `rules.json`, with no AI. Claude reviews the result each morning and repairs what breaks.

Build it yourself: `python3 build.py docs/facts`. It needs only Python 3.9+ and curl.
