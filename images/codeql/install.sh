CODEQL_VERSION="2.23.8"

cd /opt || true
curl -Lo codeql.tar.gz "https://github.com/github/codeql-action/releases/download/codeql-bundle-v${CODEQL_VERSION}/codeql-bundle-linux64.tar.gz"

tar -xvf codeql.tar.gz
rm ./*.tar.gz || true

sudo ln -s "$(realpath $PWD)/codeql/codeql" /usr/local/bin/codeql
