import urllib.request

def fetch_url(url):
    return urllib.request.urlopen(url).read()  # SSRF: no URL validation

def get_avatar(avatar_url):
    import requests
    response = requests.get(avatar_url)  # SSRF: user-controlled URL
    return response.content

def webhook_callback(callback_url, data):
    import requests
    requests.post(callback_url, json=data)  # SSRF: user-controlled callback
