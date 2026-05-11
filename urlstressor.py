import requests
import random
import string
import time

def probe_url(base_url):
    current_suffix = ""
    chars = string.ascii_letters + string.digits
    attempts = 0
    
    print(f"Starting probe on: {base_url}\n")
    
    while True:
        attempts += 1
        # Add one random character
        current_suffix += random.choice(chars)
        char_count = len(current_suffix)
        full_url = base_url + current_suffix
        
        try:
            response = requests.get(full_url, timeout=5)
            
            # Display the current status and character length
            print(f"Attempt {attempts} | Chars: {char_count} | Status: {response.status_code} | URL: {full_url}")
            
            if response.status_code >= 400:
                print(f"\n[!] Error encountered. Stopping script.")
                print(f"Final character count: {char_count}")
                break
                
        except requests.exceptions.RequestException as e:
            print(f"\n[!] Connection failed: {e}")
            break
        
        time.sleep(0.5)

if __name__ == "__main__":
    target = "https://lhohq.info/"
    probe_url(target)