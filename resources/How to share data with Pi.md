SHARED EXTERNALLY

We recommend that you [make a copy of this spreadsheet](https://docs.google.com/spreadsheets/d/1XNcqoJv8bI_Buq8VsHwqB4qa9YEQJpLgA13qpvDsVX0/edit?gid=0#gid=0), and add information about a new dataset whenever you share them. Please share the copy with quan@physicalintelligence.company 

Please also give Pi an estimate of the amount of data that you're going to be sharing with Pi on a weekly basis so that Pi can do compute planning.

[Data sharing](#data-sharing)

[Data formats](#data-formats)

[Data storage](#data-storage)

[Data etiquette](#heading=h.j2b6omdsj60p)

### Data sharing {#data-sharing}

#### Data formats {#data-formats}

Storing episodic data using [huggingface format](https://github.com/huggingface/lerobot?tab=readme-ov-file#the-lerobotdataset-format) is the preferred choice (known working version [https://github.com/huggingface/lerobot/releases/tag/v0.4.2](https://github.com/huggingface/lerobot/releases/tag/v0.4.2) that is compatible with PI’s data ingestion code).

When sharing data, it would also be great to include the [following metadata for each episode](https://docs.google.com/document/d/1Gt6NZFUpROBcOTPwi07bRYaWsW-KA_JBQ7BRJ2U9_-k/edit?tab=t.0#heading=h.nbpxvn5194fd) (having these metadata allows us to annotate the data with language labels and also filter the data more intelligently).

Please also [use this library](https://github.com/Physical-Intelligence/pi-data-sharing) to validate that the format of the dataset is correct and compute the path on GCP where the dataset should be uploaded to.

If for some reason you are not able to use the huggingface format, we recommend zarr with image compression. Storing data in hdf5 (similar to [aloha](https://github.com/tonyzhaozh/aloha)) would also work. However, hdf5 does not support image compression out of the box. We therefore recommend zarr over hdf5. Please only use hdf5 or zarr if the hugging format absolutely does not work for you. Code example below for using zarr below. 

If you are using zarr, please use ZipStore (example below), and ensure that one ZipStore is one episode (so one zip file on disk is one episode).

```py
import requests
import io
import numpy as np
import zarr
import matplotlib.pyplot as plt
from PIL import Image
import functools
import numcodecs
import simplejpeg
from zarr.storage import ZipStore


def _assert_shape(arr: np.ndarray, expected_shape: tuple[int | None, ...]):
    """Asserts that the shape of an array matches the expected shape."""
    assert len(arr.shape) == len(expected_shape), (arr.shape, expected_shape)
    for dim, expected_dim in zip(arr.shape, expected_shape):
        if expected_dim is not None:
            assert dim == expected_dim, (arr.shape, expected_shape)


class JpegCodec(numcodecs.abc.Codec):
    """Codec for JPEG compression.

    Encodes image chunks as JPEGs. Assumes that chunks are uint8 with shape (1, H, W, 3).
    """

    codec_id = "pi_jpeg"

    def __init__(self, quality: int = 95):
        super().__init__()
        self.quality = quality

    def encode(self, buf):
        _assert_shape(buf, (1, None, None, 3))
        assert buf.dtype == "uint8"
        return simplejpeg.encode_jpeg(buf[0], quality=self.quality)

    def decode(self, buf, out=None):
        return simplejpeg.decode_jpeg(buf, buffer=out)


@functools.cache
def register_codecs():
    """Register the custom codecs."""
    numcodecs.registry.register_codec(JpegCodec)


register_codecs()


def download_image(url):
    """Downloads an image from the given URL and returns it as a numpy array."""
    response = requests.get(url)
    img = Image.open(io.BytesIO(response.content))
    return np.array(img)


# Real image URL
url = "https://media.gettyimages.com/id/615881342/photo/aerial-view-of-shanghai-at-night.jpg?s=1024x1024&w=gi&k=20&c=mnjPkNj7GGxW7amEGes-V1G55ll7UfMixVNEagiLtHY="

# Download the image
image = download_image(url)

# Ensure the image has the shape (1, H, W, 3) as required by the JpegCodec
image = image[np.newaxis, :, :, :3]

# Use ZipStore for the Zarr archive
zip_store = ZipStore('combined_store.zip', mode='w')
zarr_store = zarr.group(store=zip_store)

# Set up Zarr store and compressor for the image within the group
compressor = JpegCodec(quality=90)
image_store = zarr_store.create_dataset('image', shape=image.shape, chunks=(1, image.shape[1], image.shape[2], image.shape[3]), dtype='uint8', compressor=compressor)

# Save the image to the Zarr store
image_store[:] = image

# Load the image back from the Zarr store
loaded_image = image_store[:]

# Display the loaded image
plt.imshow(loaded_image[0])
plt.axis('off')
plt.show()

# Create a sample numpy array
array = np.random.rand(100, 100)

# Save the array to the same Zarr store under a different group
array_store = zarr_store.create_dataset('array', shape=array.shape, dtype=array.dtype)
array_store[:] = array

# Load the array back from the Zarr store
loaded_array = array_store[:]

# Display the loaded array's shape to confirm
print("Loaded array shape:", loaded_array.shape)

# Optionally, show part of the array
plt.imshow(loaded_array, cmap='viridis')
plt.colorbar()
plt.show()

# Close the ZipStore
zip_store.close()
```

#### Data storage {#data-storage}

Please avoid using google drive to share data since downloading from google drive is pretty slow and onerous due to limits. PI is happy to put together a bucket for you to upload data. Ping us if you haven’t received the bucket information.

Given bucket\_name, and keys PI shares with you, you can upload data for example using the command below.

```
AWS_ACCESS_KEY_ID=<todo> AWS_SECRET_ACCESS_KEY=<todo>  aws s3 sync <local_data_folder> s3://<bucket_name>/<remote_data_folder>
```

It would be helpful to ensure the remote\_data\_folder has a semantically useful name. We recommend using the following structure for the name of the remote\_data\_folder.

\<date\_of\_upload\>\_\<unique\_identifier\_for\_the\_dataset\>

Ideally, the unique\_identifier\_for\_the\_dataset should specify how the dataset is different from datasets that were previously shared with PI.

We are also in the process of migrating to gcp. If you are sharing data with us through gcp, you can either use this snippet for interacting with gcp on the terminal

```
# Activate the service account using your JSON key
gcloud auth activate-service-account --key-file=<path_to_creds_file_pi_will_provide>

# Set the project (optional but often required)
gcloud config set project pi-external-partners

# Upload a file to GCS
gsutil cp /local/path/to/file.txt gs://<bucket_name_pi_will_provide>/path
```

Or from python

```
from google.cloud import storage

# Path to your service account key
key_path = "<path_to_creds_file_pi_will_provide>"

# Initialize client with credentials
client = storage.Client.from_service_account_json(key_path)

# Define bucket and blob
bucket = client.bucket("<bucket_name_pi_will_provide>")
blob = bucket.blob("path/in/bucket/file.txt")

# Upload a file
blob.upload_from_filename("/local/path/to/file.txt")
```

