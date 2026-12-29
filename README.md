# Weather

Live page: https://sconover.github.io/weather/facts/

Daily weather, road and ski conditions for Reno and nearby, from the National Weather Service, the Mt. Rose snow report and Donner Lake Inn's Caltrans page. `build.py` makes the page with no AI. Claude runs it each morning and repairs it when a source changes.

Build it yourself: `python3 build.py docs/facts`. It needs only Python 3.9+ and curl.
