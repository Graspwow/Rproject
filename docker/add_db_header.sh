
for f in [0-9]*-init.sql; do
  awk 'BEGIN{print "CREATE DATABASE IF NOT EXISTS chainlink;\nUSE chainlink;"} {print}' $f > tmp && mv tmp $f
  # awk 'BEGIN{print "CREATE DATABASE IF NOT EXISTS chainlink;\nUSE chainlink;"} {print}' $f > tmp
done
