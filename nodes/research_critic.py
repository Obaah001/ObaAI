"""
Research Critic - Verifies research quality and accuracy
Cross-checks facts, identifies hallucinations, flags concerns
"""

import logging
from typing import Dict, Any, List
from datetime import datetime

logger = logging.getLogger(__name__)


class ResearchCritic:
    """
    Verifies research quality by:
    1. Cross-checking claims against sources
    2. Detecting hallucinations
    3. Identifying contradictions
    4. Flagging legal/regulatory concerns
    5. Assessing overall confidence
    """
    
    def __init__(self, config):
        self.config = config
        
        # Verification thresholds
        self.min_confidence = config.get('critic_min_confidence', 0.7)
        self.require_citations = config.get('require_citations', True)
        
        # Concern keywords
        self.legal_keywords = [
            'illegal', 'lawsuit', 'litigation', 'regulation', 'compliance',
            'prohibited', 'banned', 'restricted', 'license required'
        ]
        
        self.ethical_keywords = [
            'unethical', 'privacy violation', 'data breach', 'discrimination',
            'bias', 'harmful', 'dangerous', 'controversial'
        ]
    
    async def verify_all(self, completed_subtasks: List[Dict]) -> Dict[str, Any]:
        """
        Verify all completed research subtasks.
        
        Returns comprehensive verification report.
        """
        logger.info(f"Verifying {len(completed_subtasks)} subtasks")
        
        verification_results = []
        
        for subtask in completed_subtasks:
            result = await self.verify(subtask['result'])
            verification_results.append({
                'subtask_id': subtask['id'],
                'subtask_name': subtask['name'],
                'verification': result
            })
        
        # Aggregate results
        report = self._generate_verification_report(verification_results)
        
        logger.info(f"Verification complete. Overall confidence: {report['overall_confidence']:.2f}")
        
        return report
    
    async def verify(self, result: Dict[str, Any]) -> Dict[str, Any]:
        """
        Verify a single research result.
        
        Checks:
        - Source quality
        - Claim-source alignment
        - Hallucination detection
        - Legal/ethical flags
        """
        verification = {
            'verified_at': datetime.now().isoformat(),
            'checks_performed': [],
            'issues_found': [],
            'warnings': [],
            'confidence_adjustments': []
        }
        
        # Check 1: Source verification
        source_check = self._verify_sources(result)
        verification['checks_performed'].append('source_verification')
        verification['source_quality'] = source_check
        if source_check['issues']:
            verification['issues_found'].extend(source_check['issues'])
        
        # Check 2: Citation completeness
        citation_check = self._check_citations(result)
        verification['checks_performed'].append('citation_check')
        if citation_check['missing_citations']:
            verification['issues_found'].append('Missing citations for some claims')
            verification['confidence_adjustments'].append(-0.1)
        
        # Check 3: Hallucination detection
        hallucination_check = self._detect_hallucinations(result)
        verification['checks_performed'].append('hallucination_detection')
        if hallucination_check['potential_hallucinations']:
            verification['issues_found'].extend(hallucination_check['potential_hallucinations'])
            verification['confidence_adjustments'].append(-0.2)
        
        # Check 4: Legal/regulatory flags
        legal_check = self._check_legal_concerns(result)
        verification['checks_performed'].append('legal_review')
        verification['legal_flags'] = legal_check
        if legal_check['concerns']:
            verification['warnings'].extend(legal_check['concerns'])
        
        # Check 5: Ethical concerns
        ethical_check = self._check_ethical_concerns(result)
        verification['checks_performed'].append('ethical_review')
        verification['ethical_flags'] = ethical_check
        if ethical_check['concerns']:
            verification['warnings'].extend(ethical_check['concerns'])
        
        # Calculate adjusted confidence
        original_confidence = result.get('confidence', 0.5)
        adjustments = sum(verification['confidence_adjustments'])
        adjusted_confidence = max(0.0, min(1.0, original_confidence + adjustments))
        
        verification['original_confidence'] = original_confidence
        verification['adjusted_confidence'] = adjusted_confidence
        verification['confidence_delta'] = adjustments
        
        return verification
    
    def _verify_sources(self, result: Dict) -> Dict[str, Any]:
        """Verify source quality and quantity"""
        sources = result.get('sources', [])
        
        check = {
            'source_count': len(sources),
            'quality_score': 0.0,
            'issues': []
        }
        
        # Check minimum sources
        if len(sources) < 2:
            check['issues'].append(f"Insufficient sources (found {len(sources)}, minimum 2)")
            check['quality_score'] = 0.3
        elif len(sources) < 5:
            check['quality_score'] = 0.6
        else:
            check['quality_score'] = 0.9
        
        # Check source diversity
        unique_domains = set()
        for source in sources:
            if 'http' in source:
                domain = source.split('/')[2] if '/' in source else source
                unique_domains.add(domain)
        
        if len(unique_domains) < 2 and len(sources) > 2:
            check['issues'].append("Low source diversity (multiple sources from same domain)")
            check['quality_score'] *= 0.8
        
        return check
    
    def _check_citations(self, result: Dict) -> Dict[str, Any]:
        """Check if claims are properly cited"""
        summary = result.get('summary', '')
        key_points = result.get('key_points', [])
        sources = result.get('sources', [])
        
        check = {
            'missing_citations': False,
            'citation_ratio': 0.0
        }
        
        # Simple heuristic: claims should reference sources
        total_claims = len(key_points) + (1 if summary else 0)
        source_count = len(sources)
        
        if total_claims > 0:
            check['citation_ratio'] = min(1.0, source_count / total_claims)
        
        if check['citation_ratio'] < 0.5:
            check['missing_citations'] = True
        
        return check
    
    def _detect_hallucinations(self, result: Dict) -> Dict[str, Any]:
        """Detect potential hallucinations"""
        check = {
            'potential_hallucinations': []
        }
        
        summary = result.get('summary', '').lower()
        sources = result.get('sources', [])
        
        # Red flags for hallucinations
        hallucination_indicators = [
            ('i believe', 'Uses first person - may be speculation'),
            ('probably', 'Uncertain language without citation'),
            ('likely', 'Uncertain language without citation'),
            ('it seems', 'Speculative language'),
            ('appears to be', 'Speculative language')
        ]
        
        for indicator, reason in hallucination_indicators:
            if indicator in summary and len(sources) < 3:
                check['potential_hallucinations'].append(
                    f"Found '{indicator}' with insufficient sources - {reason}"
                )
        
        # Check for specific numbers without sources
        import re
        numbers = re.findall(r'\$\d+[BM]|\d+%|\d{4}', summary)
        if numbers and len(sources) < 2:
            check['potential_hallucinations'].append(
                f"Specific figures ({', '.join(numbers[:3])}) without adequate sources"
            )
        
        return check
    
    def _check_legal_concerns(self, result: Dict) -> Dict[str, Any]:
        """Flag legal/regulatory concerns"""
        check = {
            'concerns': [],
            'severity': 'none'
        }
        
        # Check summary and key points for legal keywords
        text = result.get('summary', '') + ' ' + ' '.join(result.get('key_points', []))
        text_lower = text.lower()
        
        concerns_text = result.get('concerns', '').lower()
        
        found_keywords = []
        for keyword in self.legal_keywords:
            if keyword in text_lower or keyword in concerns_text:
                found_keywords.append(keyword)
        
        if found_keywords:
            check['concerns'].append(
                f"Legal keywords detected: {', '.join(found_keywords)}"
            )
            check['severity'] = 'high' if len(found_keywords) > 2 else 'medium'
        
        return check
    
    def _check_ethical_concerns(self, result: Dict) -> Dict[str, Any]:
        """Flag ethical concerns"""
        check = {
            'concerns': [],
            'severity': 'none'
        }
        
        text = result.get('summary', '') + ' ' + ' '.join(result.get('key_points', []))
        text_lower = text.lower()
        
        concerns_text = result.get('concerns', '').lower()
        
        found_keywords = []
        for keyword in self.ethical_keywords:
            if keyword in text_lower or keyword in concerns_text:
                found_keywords.append(keyword)
        
        if found_keywords:
            check['concerns'].append(
                f"Ethical keywords detected: {', '.join(found_keywords)}"
            )
            check['severity'] = 'high' if len(found_keywords) > 2 else 'medium'
        
        return check
    
    def _generate_verification_report(
        self,
        verification_results: List[Dict]
    ) -> Dict[str, Any]:
        """Generate overall verification report"""
        
        # Collect all issues
        all_issues = []
        all_warnings = []
        all_legal_flags = []
        all_ethical_flags = []
        
        confidences = []
        
        for vr in verification_results:
            v = vr['verification']
            all_issues.extend(v['issues_found'])
            all_warnings.extend(v['warnings'])
            
            if v.get('legal_flags', {}).get('concerns'):
                all_legal_flags.extend(v['legal_flags']['concerns'])
            
            if v.get('ethical_flags', {}).get('concerns'):
                all_ethical_flags.extend(v['ethical_flags']['concerns'])
            
            confidences.append(v['adjusted_confidence'])
        
        # Calculate overall confidence
        overall_confidence = sum(confidences) / len(confidences) if confidences else 0.0
        
        report = {
            'overall_confidence': overall_confidence,
            'total_subtasks_verified': len(verification_results),
            'issues_found': all_issues,
            'warnings': all_warnings,
            'legal_flags': all_legal_flags,
            'ethical_flags': all_ethical_flags,
            'detailed_verifications': verification_results,
            'recommendation': self._generate_recommendation(
                overall_confidence,
                all_issues,
                all_legal_flags,
                all_ethical_flags
            )
        }
        
        return report
    
    def _generate_recommendation(
        self,
        confidence: float,
        issues: List[str],
        legal_flags: List[str],
        ethical_flags: List[str]
    ) -> str:
        """Generate recommendation based on verification"""
        
        if legal_flags:
            return "ESCALATE - Legal concerns require CEO review"
        
        if ethical_flags:
            return "ESCALATE - Ethical concerns require CEO review"
        
        if confidence < self.min_confidence:
            return f"ESCALATE - Confidence {confidence:.2f} below threshold {self.min_confidence}"
        
        if len(issues) > 5:
            return "REVIEW - Multiple quality issues detected"
        
        if confidence > 0.8 and len(issues) == 0:
            return "APPROVE - High quality research"
        
        return "APPROVE - Acceptable quality with minor issues"