"""
CSV Metadata Loader
Loads and validates payer configuration from payer_targets.csv
"""
import csv
from typing import Dict, Optional
from pathlib import Path
import structlog

logger = structlog.get_logger()


class PayerConfig:
    """Represents a single payer configuration entry"""
    
    def __init__(self, row: Dict[str, str]):
        self.payer_id = row["payerId"]
        self.tax_id = row["taxId"]
        self.portal_url = row["portalUrl"]
        self.username = row["username"]
        self.password = row["password"]
        self.min_delay_ms = int(row.get("defaultMinDelayMs", "800"))
        self.max_concurrency = int(row.get("defaultMaxConcurrency", "1"))
        
        # Layout field - defaults to "A" if not specified
        self.layout = row.get("layout", "A").upper()
    
    def __repr__(self):
        return f"PayerConfig(payer_id={self.payer_id}, tax_id={self.tax_id}, layout={self.layout})"


class MetadataLoader:
    """Loads and manages payer configurations from CSV"""
    
    def __init__(self, csv_path: str = "payer_targets.csv"):
        self.csv_path = Path(csv_path)
        self.configs: Dict[str, PayerConfig] = {}
        self._load_configs()
    
    def _load_configs(self):
        """Load configurations from CSV file"""
        if not self.csv_path.exists():
            raise FileNotFoundError(f"CSV file not found: {self.csv_path}")
        
        with open(self.csv_path, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                # Key is combination of payerId and taxId
                key = f"{row['payerId']}|{row['taxId']}"
                config = PayerConfig(row)
                self.configs[key] = config
                logger.debug("loaded_config", key=key, config=config)
        
        logger.info("metadata_loaded", total_configs=len(self.configs))
    
    def get_config(self, payer_id: str, tax_id: str) -> Optional[PayerConfig]:
        """
        Retrieve configuration for a specific payer and tax ID.
        
        Args:
            payer_id: Payer identifier
            tax_id: Provider tax ID
            
        Returns:
            PayerConfig instance or None if not found
        """
        key = f"{payer_id}|{tax_id}"
        config = self.configs.get(key)
        
        if config:
            logger.debug("config_found", payer_id=payer_id, tax_id=tax_id, layout=config.layout)
        else:
            logger.warning("config_not_found", payer_id=payer_id, tax_id=tax_id)
        
        return config
    
    def validate_exists(self, payer_id: str, tax_id: str) -> None:
        """
        Validate that a configuration exists, raise ValueError if not.
        
        Args:
            payer_id: Payer identifier
            tax_id: Provider tax ID
            
        Raises:
            ValueError: If configuration is not found
        """
        config = self.get_config(payer_id, tax_id)
        if not config:
            raise ValueError(
                f"No configuration found for payerId={payer_id}, taxId={tax_id}. "
                f"Please check payer_targets.csv"
            )
