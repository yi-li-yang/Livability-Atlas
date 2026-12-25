from common import OUT, load_bundle, sample, say

if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    manifest, cells = load_bundle()
    say(manifest["version"], len(sample(cells)))
