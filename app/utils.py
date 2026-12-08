import datetime
import pynput.keyboard as pyk
import re

# Only what the app uses: liked songs, playback state/control, own playlists.
SCOPES=" ".join([
	"user-library-read", "user-library-modify",
	"user-read-currently-playing", "user-read-playback-state", "user-modify-playback-state",
	"user-read-recently-played",
	"playlist-read-private", "playlist-read-collaborative",
	"playlist-modify-public", "playlist-modify-private",
])


# SHORTCUT ACTION IDS (stored in the database: never rename)
ADD_TO_PLAYLIST="addToPlaylist"
REM_FR_PLAYLIST="removeFromPlaylist"
ADD_TO_LIKED="addToLiked"
REM_FR_LIKED="removeFromLiked"
TGL_LOOP="toggleLoop"
TGL_SHUFFLE="toggleShuffle"
PAUSE="pause"
CLOSE="close"
SHOW_WINDOW="showWindow"
NEXT_TRACK="nextTrack"
PREVIOUS_TRACK="previousTrack"
PLAY_PAUSE="playPause"
VOLUME_UP="volumeUp"
VOLUME_DOWN="volumeDown"
VOLUME_MUTE="volumeMute"


# PYNPUT UTILS

def forgeHotkey(keys:("str|list[str]"))->str:
	keys_list:list[str]=keys if type(keys) is list else [keys]

	if len(keys_list)==1:
		return keys_list[0]
	return '<'+'>+<'.join(keys_list)+'>'

# A token is <name> (may be any char, even "+": <+>) or a bare name between "+".
_HOTKEY_TOKEN=re.compile(r'<([^>]+)>|([^+<>]+)')

def getHotkey(string:str)->"list[str]":
	"""'<ctrl_l>+<f1>' / '<ctrl_l>+f1' / '<f1>' / 'f1' -> list of key names."""
	trimmed=string.replace(' ','')
	keys=[bracketed or bare for bracketed,bare in _HOTKEY_TOKEN.findall(trimmed)]
	return keys or [trimmed]


def sortedHotkey(hotkey:str):
	new_hotkey=getHotkey(hotkey)
	new_hotkey.sort()
	return forgeHotkey(new_hotkey)


def isSpecialKey(key):
	return hasattr(key,'_name_')



def formatKey(key,canonical_key):
	return key._name_ if isSpecialKey(key) else pynputKeyValue(canonical_key)



def pynputKeyValue(key:"pyk.Key | pyk.KeyCode"):
	if key==None: return None
	result=key._name_ if isSpecialKey(key) else key.char if hasattr(key,'char') else key.name if hasattr(key,'name') else key
	if result ==None: return None
	return str(result)

# OTHER
def line(ch="─", length=50) -> str:
		return ch*length

def currentTime():
	return str(datetime.datetime.now()).replace(" "," │ ")