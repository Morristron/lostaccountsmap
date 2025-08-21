import pandas as pd
import folium
from geopy.geocoders import Nominatim
from geopy.extra.rate_limiter import RateLimiter
import time

# --- Clean and standardize city/postal ---
def clean_city(city):
	if pd.isna(city):
		return ""
	city = str(city).strip().title()
	city = city.replace("Ft", "Fort").replace("Ft.", "Fort").replace("St ", "St. ").replace("Saint", "St.")
	return city

def clean_postal(postal):
	if pd.isna(postal):
		return ""
	postal = ''.join(filter(str.isalnum, str(postal).upper()))
	if len(postal) == 6:
		return postal[:3] + " " + postal[3:]
	return postal

# --- Channel classifier based on accnt_type ---
def classify_channel(accnt_type):
	if pd.isna(accnt_type):
		return "Unknown"
	accnt_type = accnt_type.strip().upper()
	if accnt_type == "RETAIL":
		return "BCLS"
	elif accnt_type == "RETAIL-PRIVATE":
		return "LRS"
	elif accnt_type == "OP":
		return "On-Premise"
	elif accnt_type == "RAS":
		return "RAS"
	else:
		return "Unknown"

# --- Sanity check: filter to valid BC locations ---
def is_valid_bc_location(lat, lon):
	return 48.0 <= lat <= 60.0 and -139.0 <= lon <= -114.0

# --- Attempt full geocode, then fallback to postal-only ---
def try_geocode(row, geocode):
	full_query = f"{row['accnt_post_code']}, {row['accnt_city']}, BC, Canada"
	location = geocode(full_query)
	if location:
		return location
	# Fallback
	postal_query = f"{row['accnt_post_code']}, BC, Canada"
	location = geocode(postal_query)
	if location:
		print(f"🧪 Postal fallback worked: {row['accnt_post_code']} → ({location.latitude}, {location.longitude})")
	return location

# --- Load lost accounts data ---
file_path = r"C:\Users\morris\Desktop\HY Georgia Peach\Lost_Distribution_Report.xlsx"
df = pd.read_excel(file_path, sheet_name="Lost Accounts Raw")

# --- Clean and classify ---
df["accnt_city"] = df["accnt_city"].apply(clean_city)
df["accnt_post_code"] = df["accnt_post_code"].apply(clean_postal)
df["channel"] = df["accnt_type"].apply(classify_channel)

# --- Set up geocoder ---
geolocator = Nominatim(user_agent="lost_accounts_mapper")
geocode = RateLimiter(geolocator.geocode, min_delay_seconds=1)

# --- Geocode loop ---
latitudes = []
longitudes = []
failed_rows = []

for i, row in df.iterrows():
	try:
		location = try_geocode(row, geocode)
		if location:
			print(f"✅ {row['accnt_name']} → ({location.latitude}, {location.longitude})")
			latitudes.append(location.latitude)
			longitudes.append(location.longitude)
		else:
			print(f"⚠️ Could not geocode: {row['accnt_post_code']}, {row['accnt_city']}")
			latitudes.append(None)
			longitudes.append(None)
			failed_rows.append(row)
	except Exception as e:
		print(f"❌ Error on row {i}: {e}")
		latitudes.append(None)
		longitudes.append(None)
		failed_rows.append(row)
	time.sleep(1)

df["latitude"] = latitudes
df["longitude"] = longitudes

# --- Save failures ---
if failed_rows:
	failed_df = pd.DataFrame(failed_rows)
	failed_df.to_csv(r"C:\Users\morris\Desktop\HY Georgia Peach\Failed_Geocodes.csv", index=False)
	print("⚠️ Failed geocodes saved to Failed_Geocodes.csv")

# --- Filter good coordinates and valid BC lat/lon ---
df_clean = df.dropna(subset=["latitude", "longitude"])
df_clean = df_clean[df_clean.apply(lambda row: is_valid_bc_location(row["latitude"], row["longitude"]), axis=1)]

# --- Channel color palette ---
channel_colors = {
	"BCLS": "red",
	"LRS": "blue",
	"On-Premise": "green",
	"RAS": "orange",
	"Unknown": "gray"
}

# --- Build the map ---
map_center = [53.7267, -127.6476]
bc_map = folium.Map(location=map_center, zoom_start=6)

for _, row in df_clean.iterrows():
	color = channel_colors.get(row["channel"], "gray")
	folium.Marker(
		location=[row["latitude"], row["longitude"]],
		popup=(
			f"<b>{row['accnt_name']}</b><br>"
			f"{row['accnt_city']} — {row['channel']}<br>"
			f"Postal: {row['accnt_post_code']}"
		),
		icon=folium.Icon(color=color, icon="info-sign")
	).add_to(bc_map)

# --- Save to HTML ---
output_path = r"C:\Users\morris\Desktop\HY Georgia Peach\Lost_Accounts_Map.html"
bc_map.save(output_path)
print(f"\n✅ Lost account map with markers saved to:\n{output_path}")
