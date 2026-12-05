import os, tempfile
os.environ.update(ERP_DB="sqlite:///" + tempfile.mktemp(suffix=".db"), ADMIN_PASSWORD="pw", SECRET_KEY="t")
